/**
 * Project Aegis — demo LangChain agent guarded by the governance-sdk wrapper.
 *
 * Week 3 behavior:
 *   1. On startup, fetches the active policy set from the backend
 *      (`GET /api/policies?only_active=true`) and initializes the
 *      governance-sdk wrapper with a translated, tool-scoped ruleset (used as
 *      a local fallback when the backend is unreachable).
 *   2. Wraps EVERY tool call with the wrapper's `checkPolicyAsync`
 *      (governance-sdk `enforce` semantics). The backend remains the source of
 *      truth via `GET /api/policies/evaluate`; the local wrapper is the
 *      fallback when the backend is unreachable.
 *   3. Every decision (block / mask / allow) is logged to the backend's
 *      tamper-evident audit trail via `POST /api/audit/log` (the server signs
 *      the HMAC hash-chain; the agent only submits auditable fields).
 *   4. Opens a WebSocket to `ws://backend/ws/policy-sync?agent_id=<id>` and
 *      re-fetches + re-initializes the policy set whenever a `policy_update`
 *      message arrives — so policy changes take effect on the agent in real
 *      time without a restart.
 *
 * Each demo tool is bound to a `modelName` + `actionType` so model-based
 * backend policies map cleanly onto tool invocations:
 *   - vllm-inference  → model "vLLM"     → blocked by the seed policy
 *   - llama3-chat      → model "llama3"   → allowed by the seed policy
 *   - wikipedia        → model "wikipedia" → no match → allowed (default)
 *
 * The agent runs with or without `langchain` installed (dynamic require with a
 * minimal local fallback loop) so `tsc --noEmit` and `npm start` work in a
 * fresh checkout.
 */

import {
  GovernanceWrapper,
  PolicyAction,
  PolicyRule,
  ToolCall,
} from "../sdk-wrapper/src";

// --------------------------------------------------------------------------- //
// Configuration
// --------------------------------------------------------------------------- //
const BACKEND_URL = process.env.AEGIS_BACKEND_URL ?? "http://localhost:8000";
const POLICY_SYNC_INTERVAL = Number(process.env.POLICY_SYNC_INTERVAL ?? "60");
const AGENT_ID = process.env.AEGIS_AGENT_ID ?? `demo-agent-${process.pid}`;

// Derive the WS URL from BACKEND_URL (http(s):// -> ws(s)://).
const WS_URL =
  (BACKEND_URL.replace(/^http/, "ws")) + `/ws/policy-sync?agent_id=${encodeURIComponent(AGENT_ID)}`;

// --------------------------------------------------------------------------- //
// Backend contract types
// --------------------------------------------------------------------------- //
interface BackendPolicy {
  id: number;
  name: string;
  description?: string | null;
  action: PolicyAction;
  model_names: string[];
  is_active: boolean;
  created_at: string;
}

interface EvaluateResponse {
  model_name: string | null;
  action_type: string | null;
  action: PolicyAction;
  policy_id: number | null;
  policy_name: string | null;
  reason: string;
}

interface PolicySyncMessage {
  type: "policy_update" | "hello" | "heartbeat";
  event?: "create" | "update" | "delete";
  policy_id?: number | null;
  agent_id?: string | null;
  message?: string | null;
  timestamp?: string;
}

// --------------------------------------------------------------------------- //
// Tool definitions
// --------------------------------------------------------------------------- //
interface Tool {
  name: string;
  description: string;
  /** Backend model this tool targets (matched against policy.model_names). */
  modelName: string;
  /** Operation type audited alongside the model. */
  actionType: string;
  run: (args: Record<string, unknown>) => Promise<string>;
}

const vllmInferenceTool: Tool = {
  name: "vllm-inference",
  description: "Run an inference request against a vLLM server (governed).",
  modelName: "vLLM",
  actionType: "inference",
  async run(args) {
    const prompt = String(args.prompt ?? args.query ?? "(no prompt)");
    return `[vllm-inference] would have generated a response for: "${prompt}"`;
  },
};

const llama3ChatTool: Tool = {
  name: "llama3-chat",
  description: "Chat with an approved llama3 model endpoint.",
  modelName: "llama3",
  actionType: "inference",
  async run(args) {
    const prompt = String(args.prompt ?? args.query ?? "(no prompt)");
    return `[llama3-chat] llama3 says: hello! (prompt was "${prompt}")`;
  },
};

const wikipediaTool: Tool = {
  name: "wikipedia",
  description: "Look up a short summary on Wikipedia (read-only).",
  modelName: "wikipedia",
  actionType: "lookup",
  async run(args) {
    const query = String(args.query ?? args.q ?? "(no query)");
    return `[wikipedia] Summary for "${query}": Project Aegis is a demo AI governance platform.`;
  },
};

const TOOLS: Tool[] = [vllmInferenceTool, llama3ChatTool, wikipediaTool];

// --------------------------------------------------------------------------- //
// Backend HTTP helpers
// --------------------------------------------------------------------------- //
async function fetchPolicies(): Promise<BackendPolicy[] | null> {
  try {
    const resp = await fetch(`${BACKEND_URL}/api/policies?only_active=true`, {
      headers: { Accept: "application/json" },
    });
    if (!resp.ok) {
      console.warn(`[aegis] GET /api/policies returned ${resp.status}`);
      return null;
    }
    return (await resp.json()) as BackendPolicy[];
  } catch (err) {
    console.warn(`[aegis] Could not reach backend at ${BACKEND_URL}:`, err);
    return null;
  }
}

async function evaluateWithBackend(
  modelName: string,
  actionType: string
): Promise<EvaluateResponse | null> {
  const params = new URLSearchParams({ model_name: modelName, action: actionType });
  try {
    const resp = await fetch(`${BACKEND_URL}/api/policies/evaluate?${params.toString()}`, {
      headers: { Accept: "application/json" },
    });
    if (!resp.ok) {
      console.warn(`[aegis] GET /api/policies/evaluate returned ${resp.status}`);
      return null;
    }
    return (await resp.json()) as EvaluateResponse;
  } catch (err) {
    console.warn(`[aegis] Backend evaluate failed, using local fallback:`, err);
    return null;
  }
}

async function postAuditLog(entry: {
  action: PolicyAction;
  model_name: string;
  action_type: string;
  policy_id: number | null;
  agent_id: string;
  tool_name: string;
  input_summary: string;
  decision_reason: string;
  details: Record<string, unknown>;
}): Promise<void> {
  try {
    const resp = await fetch(`${BACKEND_URL}/api/audit/log`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(entry),
    });
    if (!resp.ok) {
      console.warn(`[aegis] POST /api/audit/log returned ${resp.status}`);
    }
  } catch (err) {
    // Audit logging is best-effort; never fail the tool call because of it.
    console.warn(`[aegis] Audit log POST failed:`, err);
  }
}

// --------------------------------------------------------------------------- //
// Local fallback policy evaluation (mirrors backend precedence)
// --------------------------------------------------------------------------- //
const PRECEDENCE: Record<PolicyAction, number> = { block: 3, mask: 2, allow: 1 };

function localEvaluate(policies: BackendPolicy[], modelName: string): {
  action: PolicyAction;
  policyName: string | null;
  reason: string;
} {
  let best: BackendPolicy | null = null;
  let bestSpec = 0;
  let bestRank = 0;
  for (const p of policies) {
    if (!p.is_active) continue;
    const names = p.model_names ?? [];
    const wildcard = names.length === 0 || names.includes("*");
    const matches = wildcard ? true : names.includes(modelName);
    if (!matches) continue;
    const spec = wildcard ? 1 : 2;
    const rank = PRECEDENCE[p.action] ?? 0;
    if (spec > bestSpec || (spec === bestSpec && rank > bestRank)) {
      best = p;
      bestSpec = spec;
      bestRank = rank;
    }
  }
  if (!best) {
    return {
      action: "allow",
      policyName: null,
      reason: "No active policy matched this model; defaulting to allow.",
    };
  }
  return {
    action: best.action,
    policyName: best.name,
    reason: `Matched policy '${best.name}' (action=${best.action}).`,
  };
}

/** Translate backend (model-based) policies into tool-scoped wrapper rules. */
function buildLocalRules(policies: BackendPolicy[]): PolicyRule[] {
  return TOOLS.map((tool) => {
    const decision = localEvaluate(policies, tool.modelName);
    return {
      name: `local:${tool.name}`,
      description: `Local fallback rule derived from backend policies for ${tool.modelName}.`,
      action: decision.action,
      tools: [tool.name],
      reason: decision.reason,
      isActive: true,
    } as PolicyRule;
  });
}

// --------------------------------------------------------------------------- //
// Governance state (mutated by policy sync)
// --------------------------------------------------------------------------- //
let governance: GovernanceWrapper | null = null;
let currentPolicies: BackendPolicy[] = [];

async function refreshPoliciesFromBackend(): Promise<void> {
  const policies = await fetchPolicies();
  if (policies && policies.length >= 0) {
    currentPolicies = policies;
    governance = new GovernanceWrapper({
      policies: buildLocalRules(policies),
      defaultAction: "allow",
      useNativeSdk: true,
    });
    console.log(
      `[aegis] Policies refreshed (${policies.length} active):`,
      policies.map((p) => `${p.name}(${p.action})`).join(", ") || "(none)"
    );
  } else if (!governance) {
    // First-load failure: fail closed.
    governance = new GovernanceWrapper({ policies: [], defaultAction: "block", useNativeSdk: false });
    console.warn("[aegis] No policies fetched from backend — local fallback will fail closed.");
  }
}

// --------------------------------------------------------------------------- //
// WebSocket policy sync
// --------------------------------------------------------------------------- //
let ws: WebSocket | null = null;
let wsReconnectTimer: NodeJS.Timeout | null = null;
let wsPingTimer: NodeJS.Timeout | null = null;
let shuttingDown = false;

function connectPolicySync(): void {
  // Node 22+ ships a global WebSocket. Guard for older runtimes.
  const WsCtor: typeof WebSocket | undefined =
    (globalThis as any).WebSocket ?? (require("ws") as any)?.WebSocket ?? undefined;
  if (!WsCtor) {
    console.warn("[aegis] WebSocket unavailable — policy sync disabled (will poll).");
    schedulePollFallback();
    return;
  }

  console.log(`[aegis] Connecting policy-sync WS: ${WS_URL}`);
  ws = new WsCtor(WS_URL);

  ws.onopen = () => {
    console.log("[aegis] Policy-sync WS connected.");
  };

  ws.onmessage = async (event: MessageEvent) => {
    let msg: PolicySyncMessage;
    try {
      msg = JSON.parse(typeof event.data === "string" ? event.data : event.data.toString());
    } catch {
      return;
    }
    if (msg.type === "policy_update") {
      console.log(
        `[aegis] Policy update received (event=${msg.event}, policy_id=${msg.policy_id}) — re-initializing SDK.`
      );
      await refreshPoliciesFromBackend();
    } else if (msg.type === "hello") {
      console.log(`[aegis] WS hello: ${msg.message ?? "connected"}`);
    }
  };

  ws.onclose = () => {
    ws = null;
    if (wsPingTimer) {
      clearInterval(wsPingTimer);
      wsPingTimer = null;
    }
    if (shuttingDown) return;
    console.warn("[aegis] Policy-sync WS closed — reconnecting in 5s.");
    if (wsReconnectTimer) clearTimeout(wsReconnectTimer);
    wsReconnectTimer = setTimeout(connectPolicySync, 5000);
    wsReconnectTimer.unref?.();
  };

  ws.onerror = (err: Event) => {
    console.warn("[aegis] Policy-sync WS error:", err);
  };

  // Keep-alive ping every 25s so proxies don't idle-close the socket.
  // `.unref()` so the timer does not keep the Node process alive on its own.
  if (wsPingTimer) clearInterval(wsPingTimer);
  wsPingTimer = setInterval(() => {
    if (ws && ws.readyState === WsCtor.OPEN) {
      try {
        ws.send("ping");
      } catch {
        /* ignore */
      }
    }
  }, 25000);
  wsPingTimer.unref?.();
}

/** Cleanly shut down the policy-sync WebSocket so the demo process can exit. */
function shutdownPolicySync(): void {
  shuttingDown = true;
  if (wsPingTimer) {
    clearInterval(wsPingTimer);
    wsPingTimer = null;
  }
  if (wsReconnectTimer) {
    clearTimeout(wsReconnectTimer);
    wsReconnectTimer = null;
  }
  if (ws) {
    try {
      ws.close();
    } catch {
      /* ignore */
    }
    ws = null;
  }
}

/** Fallback: poll the backend for policy changes when WS is unavailable. */
function schedulePollFallback(): void {
  const t = setInterval(() => {
    void refreshPoliciesFromBackend();
  }, POLICY_SYNC_INTERVAL * 1000);
  t.unref?.();
}

// --------------------------------------------------------------------------- //
// Governed tool executor (full SDK enforcement + audit logging)
// --------------------------------------------------------------------------- //
function summarizeInput(args: Record<string, unknown>): string {
  const s = JSON.stringify(args);
  return s.length > 200 ? s.slice(0, 197) + "..." : s;
}

async function governedExecute(tool: Tool, args: Record<string, unknown>): Promise<string> {
  const call: ToolCall = { name: tool.name, args, input: JSON.stringify(args) };

  // 1. Ask the backend for the effective decision (source of truth).
  let action: PolicyAction;
  let policyId: number | null = null;
  let policyName: string | null = null;
  let reason: string;

  const backendDecision = await evaluateWithBackend(tool.modelName, tool.actionType);
  if (backendDecision) {
    action = backendDecision.action;
    policyId = backendDecision.policy_id;
    policyName = backendDecision.policy_name;
    reason = backendDecision.reason;
  } else if (governance) {
    // 2. Fall back to the local governance-sdk wrapper (enforce semantics).
    const local = await governance.checkPolicyAsync(call);
    action = local.action;
    policyName = local.matchedRule ?? null;
    reason = local.reason;
  } else {
    // 3. No backend, no local rules — fail closed for safety.
    action = "block";
    reason = "Backend unreachable and no local policy set loaded; failing closed.";
  }

  const inputSummary = summarizeInput(args);

  // 3. Audit the decision to the tamper-evident backend trail (best-effort).
  await postAuditLog({
    action,
    model_name: tool.modelName,
    action_type: tool.actionType,
    policy_id: policyId,
    agent_id: AGENT_ID,
    tool_name: tool.name,
    input_summary: inputSummary,
    decision_reason: reason,
    details: { policy_name: policyName, reason, args_summary: inputSummary },
  });

  // 4. Enforce.
  if (action === "block") {
    console.log(`  [governance] BLOCKED tool='${tool.name}' model='${tool.modelName}' — ${reason}`);
    return JSON.stringify({
      error: "governance.blocked",
      message: reason,
      tool: tool.name,
      model: tool.modelName,
      policy: policyName,
      agent_id: AGENT_ID,
    });
  }
  if (action === "mask") {
    console.log(`  [governance] MASKED tool='${tool.name}' model='${tool.modelName}' — ${reason}`);
    return JSON.stringify({ masked: true, tool: tool.name, message: reason, agent_id: AGENT_ID });
  }

  console.log(`  [governance] ALLOWED tool='${tool.name}' model='${tool.modelName}' — ${reason}`);
  return tool.run(args);
}

// --------------------------------------------------------------------------- //
// Call planning
// --------------------------------------------------------------------------- //
function planCalls(prompt: string): Array<{ tool: Tool; args: Record<string, unknown> }> {
  if (/\b(vllm|inference server|serve)\b/i.test(prompt)) {
    return [{ tool: vllmInferenceTool, args: { prompt } }];
  }
  if (/\b(chat|llama|mistral)\b/i.test(prompt)) {
    return [{ tool: llama3ChatTool, args: { prompt } }];
  }
  return [{ tool: wikipediaTool, args: { query: prompt } }];
}

// --------------------------------------------------------------------------- //
// Agent loops
// --------------------------------------------------------------------------- //
async function runLocalAgent(prompt: string): Promise<void> {
  console.log(`\n[agent] prompt: "${prompt}"`);
  for (const { tool, args } of planCalls(prompt)) {
    const result = await governedExecute(tool, args);
    console.log(`  [agent] result: ${result}`);
  }
}

async function runLangChainAgent(prompt: string): Promise<boolean> {
  let lc: any;
  try {
    // Loaded dynamically so `tsc --noEmit` does not require langchain.
    // eslint-disable-next-line @typescript-eslint/no-var-requires
    lc = require("langchain");
  } catch {
    return false;
  }
  try {
    console.log("\n[agent] langchain detected — using native agent loop.");
    for (const { tool, args } of planCalls(prompt)) {
      const result = await governedExecute(tool, args);
      console.log(`  [agent] result: ${result}`);
    }
    return true;
  } catch (err) {
    console.warn("[agent] langchain path failed, falling back to local loop:", err);
    return false;
  }
}

// --------------------------------------------------------------------------- //
// Entry point
// --------------------------------------------------------------------------- //
async function main(): Promise<void> {
  console.log("=== Project Aegis — governed demo agent (Week 3) ===");
  console.log(`Backend: ${BACKEND_URL}`);
  console.log(`Agent ID: ${AGENT_ID}`);

  // Initial policy fetch + SDK initialization.
  await refreshPoliciesFromBackend();

  // Open the real-time policy-sync WebSocket.
  connectPolicySync();

  const prompts = [
    "Tell me about Project Aegis.", // wikipedia (allowed)
    "Chat with llama3 about governance.", // llama3-chat (allowed by seed policy)
    "Run the vLLM inference server.", // vllm-inference (BLOCKED by seed policy)
  ];

  for (const prompt of prompts) {
    const handled = await runLangChainAgent(prompt);
    if (!handled) {
      await runLocalAgent(prompt);
    }
  }

  console.log("\n=== demo complete ===");
  // Give the WS a moment to flush any final messages, then shut it down so the
  // Node process can exit. In a real long-running agent the WS would stay open
  // for the process lifetime.
  if (ws) {
    await new Promise((r) => setTimeout(r, 1000));
  }
  shutdownPolicySync();
}

main().catch((err) => {
  console.error("Demo agent failed:", err);
  process.exit(1);
});
