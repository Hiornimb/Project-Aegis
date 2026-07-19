/**
 * Project Aegis — governance-sdk wrapper.
 *
 * Provides a small, typed facade over the `governance-sdk` package that
 * initializes the SDK with a policy set and exposes a `checkPolicy(toolCall)`
 * method used to guard LangChain tool invocations.
 *
 * Design notes
 * ------------
 * - The wrapper loads `governance-sdk` dynamically if it is installed. When
 *   the package is absent (e.g. in CI or a fresh checkout), it falls back to
 *   a built-in evaluator that implements the same semantics. This keeps the
 *   wrapper usable and type-checkable without a network install.
 * - All public types are declared here so consumers (demo agents, downstream
 *   services) compile against a stable contract regardless of the underlying
 *   SDK version.
 */

/** Enforcement action returned by the policy engine. */
export type PolicyAction = "allow" | "block" | "mask";

/** A single governance policy rule. */
export interface PolicyRule {
  /** Unique, human-readable name. */
  name: string;
  description?: string;
  action: PolicyAction;
  /**
   * Tool names this rule applies to. An empty array acts as a wildcard
   * (matches every tool).
   */
  tools?: string[];
  /** If provided, the rule only matches calls whose `args` contain these keys. */
  requiredArgKeys?: string[];
  /** Optional free-text reason surfaced in the decision for audit logs. */
  reason?: string;
  isActive?: boolean;
}

/** A tool call that the agent intends to execute. */
export interface ToolCall {
  /** Logical name of the tool, e.g. "wikipedia", "shell", "http". */
  name: string;
  /** Arguments object that will be passed to the tool. */
  args?: Record<string, unknown>;
  /** Natural-language input that produced this call (for logging). */
  input?: string;
}

/** The decision returned by `checkPolicy`. */
export interface PolicyDecision {
  action: PolicyAction;
  matchedRule?: string;
  reason: string;
  /** When `action === "block"`, a safe replacement result to return. */
  blockedResult?: unknown;
}

/** Options accepted by the {@link GovernanceWrapper} constructor. */
export interface GovernanceWrapperOptions {
  policies: PolicyRule[];
  /**
   * Default action when no rule matches. Defaults to `"allow"` so the wrapper
   * is fail-open by default; set to `"block"` for fail-closed behavior.
   */
  defaultAction?: PolicyAction;
  /** Optional logger; defaults to the global `console`. */
  logger?: Pick<Console, "log" | "warn" | "error">;
  /** When true, attempt to delegate evaluation to the real governance-sdk. */
  useNativeSdk?: boolean;
}

/** Shape of the dynamically-loaded governance-sdk evaluator. */
interface NativeGovernanceSdk {
  evaluate(call: ToolCall, policies: PolicyRule[]): {
    action: PolicyAction;
    rule?: string;
    reason?: string;
  };
}

const PRECEDENCE: Record<PolicyAction, number> = {
  block: 3,
  mask: 2,
  allow: 1,
};

/**
 * Specificity rank for a rule w.r.t. a call.
 *   2 = rule names this tool explicitly (or matches via requiredArgKeys)
 *   1 = wildcard rule (no `tools` constraint)
 *   0 = does not match
 */
function specificityOf(rule: PolicyRule, call: ToolCall): number {
  if (!matchesRule(rule, call)) return 0;
  if (rule.tools && rule.tools.length > 0) return 2;
  return 1;
}

function matchesRule(rule: PolicyRule, call: ToolCall): boolean {
  if (rule.isActive === false) return false;
  if (rule.tools && rule.tools.length > 0 && !rule.tools.includes(call.name)) {
    return false;
  }
  if (rule.requiredArgKeys && rule.requiredArgKeys.length > 0) {
    const args = call.args ?? {};
    const hasAll = rule.requiredArgKeys.every((k) => Object.prototype.hasOwnProperty.call(args, k));
    if (!hasAll) return false;
  }
  return true;
}

/**
 * Load the native `governance-sdk` if available. Returns `null` when the
 * package is not installed so callers can fall back to the built-in evaluator.
 */
async function loadNativeSdk(): Promise<NativeGovernanceSdk | null> {
  try {
    // `require` is used (rather than a static `import`) so that TypeScript
    // compilation never depends on the package being resolvable.
    // eslint-disable-next-line @typescript-eslint/no-var-requires
    const mod = require("governance-sdk");
    if (mod && typeof mod.evaluate === "function") {
      return { evaluate: mod.evaluate };
    }
    if (mod && mod.default && typeof mod.default.evaluate === "function") {
      return { evaluate: mod.default.evaluate };
    }
    return null;
  } catch {
    return null;
  }
}

/**
 * Governance wrapper around `governance-sdk`.
 *
 * @example
 * ```ts
 * const gw = new GovernanceWrapper({
 *   policies: [
 *     { name: "block-shell", action: "block", tools: ["shell"], reason: "Shell access disabled" },
 *   ],
 * });
 * const decision = gw.checkPolicy({ name: "shell", args: { cmd: "rm -rf /" } });
 * if (decision.action === "block") {
 *   console.log("Blocked:", decision.reason);
 * }
 * ```
 */
export class GovernanceWrapper {
  private readonly policies: PolicyRule[];
  private readonly defaultAction: PolicyAction;
  private readonly logger: Pick<Console, "log" | "warn" | "error">;
  private readonly useNativeSdk: boolean;
  private nativeSdkPromise: Promise<NativeGovernanceSdk | null> | null = null;

  constructor(opts: GovernanceWrapperOptions) {
    this.policies = opts.policies.map((p) => ({ isActive: true, ...p }));
    this.defaultAction = opts.defaultAction ?? "allow";
    this.logger = opts.logger ?? console;
    this.useNativeSdk = opts.useNativeSdk ?? true;
  }

  /** Add a policy at runtime. */
  addPolicy(rule: PolicyRule): void {
    this.policies.push({ isActive: true, ...rule });
  }

  /** List the currently registered policies. */
  listPolicies(): readonly PolicyRule[] {
    return this.policies;
  }

  /**
   * Synchronously evaluate a tool call against the policy set.
   *
   * Uses the built-in evaluator. Precedence (highest to lowest):
   * `block` > `mask` > `allow`. The first matching rule at the highest
   * precedence wins.
   */
  checkPolicy(call: ToolCall): PolicyDecision {
    let best: PolicyRule | null = null;
    let bestSpec = 0;
    let bestRank = 0;

    for (const rule of this.policies) {
      const spec = specificityOf(rule, call);
      if (spec === 0) continue;
      const rank = PRECEDENCE[rule.action] ?? 0;
      // Specificity beats action precedence: a rule that names the tool
      // explicitly wins over a wildcard rule regardless of action.
      if (spec > bestSpec || (spec === bestSpec && rank > bestRank)) {
        best = rule;
        bestSpec = spec;
        bestRank = rank;
      }
    }

    if (!best) {
      return {
        action: this.defaultAction,
        reason: "No policy matched; applying default action.",
      };
    }

    const reason = best.reason ?? `Matched policy '${best.name}' (action=${best.action}).`;
    const decision: PolicyDecision = {
      action: best.action,
      matchedRule: best.name,
      reason,
    };

    if (best.action === "block") {
      decision.blockedResult = {
        error: "governance.blocked",
        message: reason,
        rule: best.name,
        tool: call.name,
      };
    }

    if (best.action !== "allow") {
      this.logger.warn(
        `[governance] ${best.action.toUpperCase()} tool='${call.name}' rule='${best.name}'`
      );
    } else {
      this.logger.log(`[governance] ALLOW tool='${call.name}' rule='${best.name}'`);
    }

    return decision;
  }

  /**
   * Asynchronously evaluate a tool call, delegating to the native
   * `governance-sdk` when it is installed. Falls back to {@link checkPolicy}.
   */
  async checkPolicyAsync(call: ToolCall): Promise<PolicyDecision> {
    if (!this.useNativeSdk) {
      return this.checkPolicy(call);
    }
    if (this.nativeSdkPromise === null) {
      this.nativeSdkPromise = loadNativeSdk();
    }
    const sdk = await this.nativeSdkPromise;
    if (!sdk) {
      return this.checkPolicy(call);
    }
    try {
      const result = sdk.evaluate(call, this.policies);
      return {
        action: result.action,
        matchedRule: result.rule,
        reason: result.reason ?? `governance-sdk evaluated tool='${call.name}'.`,
      };
    } catch (err) {
      this.logger.error("[governance] native SDK threw, falling back:", err);
      return this.checkPolicy(call);
    }
  }

  /**
   * Guard an async tool executor. If the policy decision is `block`, the
   * executor is never called and `blockedResult` is returned instead.
   */
  async guard<T>(
    call: ToolCall,
    executor: (call: ToolCall) => Promise<T>
  ): Promise<T | unknown> {
    const decision = await this.checkPolicyAsync(call);
    if (decision.action === "block") {
      this.logger.warn(`[governance] Guard blocked tool='${call.name}'`);
      return decision.blockedResult ?? { error: "governance.blocked", message: decision.reason };
    }
    return executor(call);
  }
}

/**
 * Convenience factory: build a wrapper from a plain policy array using
 * sensible defaults (fail-open, native SDK enabled).
 */
export function createGovernanceWrapper(policies: PolicyRule[]): GovernanceWrapper {
  return new GovernanceWrapper({ policies });
}
