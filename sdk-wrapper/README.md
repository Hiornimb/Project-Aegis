# @aegis/governance-wrapper

TypeScript facade over [`governance-sdk`](https://www.npmjs.com/package/governance-sdk) used by Project Aegis to guard LangChain tool calls.

## Install

```bash
npm install
```

## Build / type-check

```bash
npm run build    # emit dist/
npm run check    # tsc --noEmit
```

## Usage

```ts
import { GovernanceWrapper, PolicyRule } from "@aegis/governance-wrapper";

const policies: PolicyRule[] = [
  {
    name: "block-shell",
    action: "block",
    tools: ["shell"],
    reason: "Shell access is disabled for governed agents.",
  },
  {
    name: "mask-pii",
    action: "mask",
    tools: ["http"],
    requiredArgKeys: ["url"],
    reason: "Outbound HTTP calls are masked for audit.",
  },
];

const gw = new GovernanceWrapper({ policies });

const decision = gw.checkPolicy({ name: "shell", args: { cmd: "rm -rf /" } });
if (decision.action === "block") {
  console.log("Blocked:", decision.reason);
}
```

## API

### `GovernanceWrapper`

| Method | Description |
|--------|-------------|
| `checkPolicy(call)` | Synchronously evaluate a tool call against the policy set. |
| `checkPolicyAsync(call)` | Asynchronously evaluate, delegating to the native `governance-sdk` when installed. |
| `guard(call, executor)` | Run an async executor only when the policy allows it. |
| `addPolicy(rule)` | Register a policy at runtime. |
| `listPolicies()` | Return the active policy set. |

### Policy precedence

`block` (3) > `mask` (2) > `allow` (1). The first matching rule at the highest precedence wins.

## Native SDK fallback

The wrapper loads `governance-sdk` dynamically via `require`. When the package
is not installed it transparently falls back to a built-in evaluator with
identical semantics, so the wrapper remains usable and type-checkable in CI.
