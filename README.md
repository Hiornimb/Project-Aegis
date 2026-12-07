<div align="center">

# 🛡️ Project Aegis

**End-to-end AI Governance Platform** — discover, decide, and prove control over every AI workload running on Kubernetes.

[![CI](https://img.shields.io/github/actions/workflow/status/Hyelzor/Project-Aegis/ci.yml?branch=master&logo=github&label=CI)](https://github.com/Hyelzor/Project-Aegis/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.139-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Kubernetes](https://img.shields.io/badge/Kubernetes-1.28+-326CE5.svg?logo=kubernetes&logoColor=white)](https://kubernetes.io/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1.svg?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Helm](https://img.shields.io/badge/Helm-3.12+-0F1689.svg?logo=helm&logoColor=white)](https://helm.sh/)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

</div>

---

Project Aegis integrates **[OpenA2A](https://github.com/)** scanning, a **`governance-sdk`** enforcement wrapper, and a **`k8s-aibom`** controller to deliver policy enforcement, **ML-BOM (Machine-Learning Bill of Materials)** ingestion, and automated governance scanning for AI workloads on Kubernetes — all backed by a **tamper-evident, HMAC-signed audit chain**.

> **Why it matters:** AI is shipping faster than governance can follow. Aegis makes every model discoverable, every decision enforceable in real time, and every action *cryptographically provable* — so you can satisfy the EU AI Act, NIST AI RMF, and ISO 42001 with continuous evidence instead of point-in-time audits.

---

## Table of contents

- [Prerequisites](#prerequisites)
- [Quickstart](#quickstart)
  - [Step 0 — Configure the environment](#step-0--configure-the-environment)
  - [Option A — Docker Compose (full stack)](#option-a--docker-compose-full-stack)
  - [Option B — Kubernetes via Helm (4 commands)](#option-b--kubernetes-via-helm-4-commands)
  - [Option C — Local development](#option-c--local-development)
- [Architecture](#architecture)
- [Tech stack](#tech-stack)
- [API reference](#api-reference)
- [Human-in-the-Loop (HITL) testing](#human-in-the-loop-hitl-testing)
- [Tamper-evident audit trail](#tamper-evident-audit-trail)
- [Real-time policy sync (WebSocket)](#real-time-policy-sync-websocket)
- [Dashboard UI](#dashboard-ui-react--vite--tailwind--recharts)
- [OPA / Rego GitOps policy engine](#opa--rego-gitops-policy-engine)
- [Alerting (Slack + Email)](#alerting-slack--email)
- [Prometheus metrics + Grafana](#prometheus-metrics--grafana)
- [Advanced Shadow-AI detection](#advanced-shadow-ai-detection)
- [Compliance reports](#compliance-reports)
- [Helm chart](#helm-chart-one-command-k8s-deployment)
- [CI/CD](#cicd-github-actions)
- [Testing](#testing)
- [Configuration](#configuration)
- [⚠️ Troubleshooting common issues](#troubleshooting)
- [🤝 Contributing](#contributing)
- [📜 License](#license)

---

## Prerequisites

Project Aegis is cloud-native. The exact versions below are what the project is
built and tested against; older versions may work but are not supported.

| Tool | Minimum version | Used for | How to verify |
|------|-----------------|----------|---------------|
| **Python** | 3.11+ | Backend (FastAPI) | `python3 --version` |
| **Docker** | 24.0+ | Container builds / single-image deploy | `docker --version` |
| **Docker Compose** | v2 (plugin) | Local full-stack stack | `docker compose version` |
| **Kubernetes** | 1.28+ | `k8s-aibom` controller + manifests (`apps/v1`, `networking.k8s.io/v1`) | `kubectl version --client` |
| **Helm** | 3.12+ | One-command cluster deploy | `helm version` |
| **Node.js** | 20+ | Dashboard UI, `governance-sdk` wrapper, demo agent | `node --version` |
| **PostgreSQL** | 16 | Primary data store (bundled in Docker/Helm) | `psql --version` |
| **kubectl** | 1.28+ | Cluster interaction | `kubectl version --client` |
| **Git** | 2.30+ | Cloning, OPA GitOps policy sync | `git --version` |

> **No Postgres or `opena2a` binary?** That's fine. The backend runs against
> SQLite for local hacking (`DB_URL=sqlite:///./aegis.db`), and scans degrade
> gracefully to a mocked result when the `opena2a` CLI is absent.

---

## Quickstart

### Step 0 — Configure the environment

**Before starting anything, copy the example environment file and adjust it:**

```bash
cp .env.example .env
```

`.env` is git-ignored and holds every runtime setting. The most important keys:

| Variable | Required? | Default | Purpose |
|----------|-----------|---------|---------|
| `DATABASE_URL` | **Yes** | `postgresql://aegis:aegis_password@postgres:5432/aegis_governance` | Primary DB URL. A bare `postgresql://` is auto-rewritten to the `psycopg` driver. For local SQLite use `sqlite:///./aegis.db`. |
| `DB_URL` | Optional | (SQLAlchemy form of `DATABASE_URL`) | Backward-compatible SQLAlchemy URL. The backend reads `DATABASE_URL` first, then `DB_URL`. |
| `AEGIS_AUDIT_HMAC_SECRET` | **Yes (prod)** | `change-me-...` | High-entropy secret for the tamper-evident audit hash-chain. **Must stay constant across restarts** — changing it invalidates every stored `hmac_hash`. Generate one with `openssl rand -hex 32`. |
| `AEGIS_AUTH_ENABLED` | No | `false` | Set `true` to require API-key auth for HITL approve/reject + policy management. |
| `AEGIS_ADMIN_API_KEY` | When auth on | `aegis-admin-dev-key` | Admin (approver) API key. Sent as the `X-AEGIS-API-Key` header. |
| `OPA_POLICY_PATH` | No | `policies/policies.rego` | Path to the Rego policy bundle (local file or `git+https://...`). |
| `OPENA2A_PATH` | No | `/opt/opena2a/opena2a` | Path to the `opena2a` binary. When absent, scans degrade to a mocked result. |
| `SLACK_WEBHOOK_URL` | No | _(empty)_ | Incoming-webhook URL for Slack alerts. Leave empty to disable. |
| `GOVERNANCE_SCORE_ALERT_THRESHOLD` | No | `50` | Governance score below this triggers a low-score alert. |

> **Note:** Aegis does **not** use Redis or a generic `SECRET_KEY`. The only
> secret is `AEGIS_AUDIT_HMAC_SECRET` (audit chain integrity). See the full
> [Configuration](#configuration) section for every variable.

---

### Option A — Docker Compose (full stack)

```bash
cp .env.example .env          # Step 0 (see above)
make docker-up                # builds + starts Postgres, backend, dashboard-ui; runs migrations + seeds policies
```

Then open:

| URL | What |
|-----|------|
| http://localhost:5173 | React governance dashboard |
| http://localhost:8000/docs | FastAPI Swagger UI (auto-generated) |
| http://localhost:8000/metrics | Prometheus metrics |

Tear down with `make docker-down`.

---

### Option B — Kubernetes via Helm (4 commands)

```bash
# 1. Start a cluster and build the single-container image (API + dashboard bundled) into it
minikube start --cpus=4 --memory=4g          # or:  kind create cluster
eval "$(minikube docker-env)"
docker build -t aegis:0.4.0 .

# 2. Install the full stack (local image; embedded dashboard; bundled Postgres)
helm install aegis ./helm/aegis -n aegis-system --create-namespace \
  --set backend.image.repository=aegis --set backend.image.tag=0.4.0 \
  --set backend.image.pullPolicy=Never --set dashboard.enabled=false \
  --set backend.secrets.auditHmacSecret="$(openssl rand -hex 32)"

# 3. Wait for rollout, then open the single origin (UI + /docs + /metrics)
kubectl -n aegis-system rollout status deploy/aegis-backend
kubectl -n aegis-system port-forward svc/aegis-backend 8000:8000
# → http://localhost:8000   (dashboard)   ·   /docs (Swagger)   ·   /metrics
```

> The single-container image serves the React dashboard **and** the API from one
> origin (FastAPI `StaticFiles` mount), so there is no CORS and one URL covers
> everything. See [HELM.md](HELM.md) for the full production chart guide
> (ingress + TLS, external DB, replicas, OPA GitOps, ServiceMonitor).

---

### Option C — Local development

```bash
cp .env.example .env
make install            # pip + npm installs (backend + sdk + demo + dashboard)
make migrate            # apply Alembic migrations
make run                # uvicorn with reload (http://localhost:8000)
make dashboard-dev      # Vite dashboard on :5173 (proxies /api to :8000)
```

> Ensure a PostgreSQL instance is reachable. You can start only Postgres with
> `docker-compose up -d postgres` and point `DATABASE_URL` in `.env` to
> `localhost`. For quick local hacking you can also run the backend against
> SQLite: `DB_URL=sqlite:///./aegis.db make migrate && DB_URL=sqlite:///./aegis.db make run`.

---

## Architecture

![Project Aegis architecture — Kubernetes cluster with k8s-aibom discovering AI workloads and emitting ML-BOMs to the FastAPI backend, which feeds the policy engine, OPA/Rego, PostgreSQL, the HMAC audit chain, alerting, and a React dashboard, with a governed LangChain agent on the edge.](ARCHITECTURE.svg)

> 🖼️ A vector version of the diagram is available at [`ARCHITECTURE.svg`](ARCHITECTURE.svg). If the image above does not render in your viewer, use the ASCII fallback below.

```
                         ┌───────────────────────────────────────────────┐
                         │                Kubernetes Cluster              │
                         │                (Minikube / Kind)               │
                         │                                               │
   AI Workloads  ─────►  │  ┌───────────────┐    ML-BOM    ┌──────────┐  │
  (Pods / Deployments)   │  │  k8s-aibom    │ ──────────► │ Backend  │  │
                         │  │  Controller   │   webhook    │ (FastAPI)│  │
                         │  └───────────────┘              └────┬─────┘  │
                         └───────────────────────────────────────┼───────┘
                                                                   │
                              ┌────────────────────────────────────┼─────┐
                              │        Governance Plane            │     │
                              │                                    ▼     │
                              │  ┌────────────┐  ┌────────────┐ ┌────────┐│
                              │  │  Policies  │  │ ScanResult │ │Postgres││
                              │  │   Engine   │  │  Store     │ │   DB   ││
                              │  └─────┬──────┘  └─────▲──────┘ └────────┘│
                              │        │               │                  │
                              │        ▼               │                  │
                              │  ┌────────────┐  ┌─────┴──────┐           │
                              │  │ OpenA2A    │  │ governance │           │
                              │  │ Scanner    │  │  -sdk (TS) │           │
                              │  │  (CLI)     │  │  wrapper   │           │
                              │  └────────────┘  └─────┬──────┘           │
                              └────────────────────────┼──────────────────┘
                                                       │
                                              ┌────────▼─────────┐
                                              │  Demo LangChain  │
                                              │  Agent (governed)│
                                              └──────────────────┘
```

**Data flow:**

1. `k8s-aibom` discovers AI workloads in the cluster and emits ML-BOM documents.
2. ML-BOMs are POSTed to the FastAPI backend webhook (`POST /webhook/mlbom`) and stored in PostgreSQL.
3. The webhook validates the CycloneDX ML-BOM shape (400 on invalid payloads) and **automatically triggers an OpenA2A scan** as a background task, storing a `ScanResult` (governance score, issues, recommendations). Workloads with no governing policy trigger a **Shadow-AI alert**.
4. The policy engine evaluates models against active `Policy` rules (block / allow / mask) via `GET /api/policies/evaluate`.
5. The TypeScript `governance-sdk` wrapper guards LangChain tool calls in demo agents — each call is checked against the backend and the decision is recorded in the **tamper-evident `AuditLog`** (HMAC hash-chain) via `POST /api/audit/log`.
6. Policy changes are pushed to agents in real time over the `/ws/policy-sync` **WebSocket**; agents re-fetch and re-initialize on update.
7. The dashboard APIs aggregate everything for the React UI; blocked actions and low scores trigger **Slack/Email alerts**.

---

## Tech stack

| Layer | Technology |
|-------|------------|
| Backend | Python 3.11, FastAPI 0.139, SQLAlchemy 2.0, Alembic 1.18, Pydantic 2.13 |
| Database | PostgreSQL 16 (Docker / StatefulSet) |
| Kubernetes | Minikube / Kind, `k8s-aibom` controller (`apps/v1`, `networking.k8s.io/v1`) |
| SDK Wrapper | TypeScript 7.0, `governance-sdk` |
| Demo Agent | LangChain, `governance-sdk`, WebSocket policy sync |
| Dashboard UI | React 19, Vite 8, Tailwind CSS 4, Recharts 3 |
| CLI Scanner | OpenA2A (`opena2a review --json`) |
| Real-time | FastAPI WebSocket (`/ws/policy-sync`) |
| Audit Integrity | HMAC-SHA256 hash-chain (`AEGIS_AUDIT_HMAC_SECRET`) |
| Policy-as-Code | OPA / Rego (GitOps-loaded) |
| Alerting | Slack webhooks + SMTP email (stdlib) |
| Monitoring | Prometheus client + Grafana dashboard |
| Containerization | Docker (multi-stage), docker-compose, Helm chart |

---

## API reference

The API is served under `/` (health/metrics), `/webhook/`, `/api/`, and `/ws/`.
Interactive docs are always available at **`http://localhost:8000/docs`**
(Swagger UI) and **`/redoc`** once the backend is running.

### Health & readiness

```bash
curl http://localhost:8000/health
```
```json
{ "status": "ok" }
```

```bash
curl http://localhost:8000/health/ready
```
```json
{
  "status": "ok",
  "ws_connections": 2,
  "opa_backend": "python-fallback",
  "opa_version": "f3a1c2d4"
}
```

---

### Submit an ML-BOM (the ingestion webhook)

Receives an ML-BOM document from `k8s-aibom` (or any caller), validates the
CycloneDX shape, persists it, and kicks off a background OpenA2A scan + Shadow-AI
checks. Returns 400 on an invalid payload.

```bash
curl -X POST http://localhost:8000/webhook/mlbom \
  -H "Content-Type: application/json" \
  -d '{
    "cluster_name": "kind-aegis",
    "workload_name": "default/llama-server",
    "model_name": "vLLM",
    "framework": "vllm",
    "bom": {
      "bomFormat": "CycloneDX",
      "specVersion": "1.5",
      "components": [{"type": "library", "name": "vllm", "version": "0.4.0"}]
    }
  }'
```

**Request body** (`MLBOMIn`):

```json
{
  "cluster_name": "kind-aegis",
  "workload_name": "default/llama-server",
  "model_name": "vLLM",
  "framework": "vllm",
  "bom": {
    "bomFormat": "CycloneDX",
    "specVersion": "1.5",
    "components": [{"type": "library", "name": "vllm", "version": "0.4.0"}]
  }
}
```

**Response** `200 OK` (`MLBOMOut`):

```json
{
  "id": 1,
  "cluster_name": "kind-aegis",
  "workload_name": "default/llama-server",
  "model_name": "vLLM",
  "framework": "vllm",
  "bom_json": {
    "bomFormat": "CycloneDX",
    "specVersion": "1.5",
    "components": [{"type": "library", "name": "vllm", "version": "0.4.0"}]
  },
  "created_at": "2026-07-27T11:30:00Z"
}
```

---

### List ML-BOMs & scans

```bash
# List recently ingested ML-BOMs
curl http://localhost:8000/api/mlbom?limit=10

# List all scan results for a given ML-BOM
curl http://localhost:8000/api/mlbom/1/scans
```

---

### Trigger a scan

Run an OpenA2A review against a stored ML-BOM. Degrades to a mocked result
(with install instructions) if the `opena2a` CLI is unavailable.

```bash
curl -X POST http://localhost:8000/api/scan/1
```

**Response** `200 OK` (`ScanTriggerResponse`):

```json
{
  "mlbom_id": 1,
  "scan_id": 3,
  "governance_score": 85.0,
  "issues": [{"code": "no_governance_policy", "severity": "high"}],
  "recommendations": ["Attach an allow/block policy for model 'vLLM'"],
  "mocked": false,
  "message": null
}
```

---

### Policies — list, create, get, update, delete

Policies map model names to an action (`block` | `allow` | `mask`). Every
create / update / delete broadcasts a `policy_update` over the
`/ws/policy-sync` WebSocket so connected agents re-fetch in real time.

**List policies** (optionally only active ones):

```bash
curl "http://localhost:8000/api/policies?only_active=true"
```
```json
[
  {
    "id": 1,
    "name": "block-unauthorized-inference-servers",
    "description": "Block models not on the allow-list",
    "action": "block",
    "model_names": ["vLLM", "Triton"],
    "is_active": true,
    "created_at": "2026-07-27T11:00:00Z"
  }
]
```

**Create a policy** (`PolicyIn` → `201` `PolicyOut`). Returns `409` on a duplicate
name or a conflicting action over an overlapping model set:

```bash
curl -X POST http://localhost:8000/api/policies \
  -H "Content-Type: application/json" \
  -d '{
    "name": "allow-approved-models",
    "description": "Allow only approved models",
    "action": "allow",
    "model_names": ["llama3", "mistral"],
    "is_active": true
  }'
```

**Request body** (`PolicyIn`):

```json
{
  "name": "allow-approved-models",
  "description": "Allow only approved models",
  "action": "allow",
  "model_names": ["llama3", "mistral"],
  "is_active": true
}
```

**Get / update / delete** a single policy:

```bash
curl http://localhost:8000/api/policies/2
curl -X PUT http://localhost:8000/api/policies/2 \
  -H "Content-Type: application/json" \
  -d '{"action": "mask", "model_names": ["llama3", "mistral", "phi3"]}'
curl -X DELETE http://localhost:8000/api/policies/2     # 204 No Content
```

---

### Evaluate the effective policy for a model

Returns the effective action (`block` | `allow` | `mask`) for a
`(model_name, action)` pair. When no active policy matches, the effective
action is `allow` (fail-open).

```bash
curl "http://localhost:8000/api/policies/evaluate?model_name=vLLM&action=inference"
```

**Response** (`PolicyEvaluateResponse`):

```json
{
  "model_name": "vLLM",
  "action_type": "inference",
  "action": "block",
  "policy_id": 1,
  "policy_name": "block-unauthorized-inference-servers",
  "reason": "Model 'vLLM' is blocked by policy 'block-unauthorized-inference-servers'."
}
```

---

### Audit log — record an event & verify the chain

The server computes the HMAC hash-chain on every POST, so agents only submit the
auditable fields and never need the secret. A `block` action also dispatches a
policy-violation alert (best-effort).

```bash
curl -X POST http://localhost:8000/api/audit/log \
  -H "Content-Type: application/json" \
  -d '{
    "action": "block",
    "model_name": "vLLM",
    "action_type": "inference",
    "agent_id": "demo-agent-1",
    "tool_name": "vllm-inference",
    "decision_reason": "Blocked by block-unauthorized-inference-servers",
    "details": {"tool": "vllm-inference"}
  }'
```

**Request body** (`AuditLogIn`):

```json
{
  "mlbom_id": null,
  "policy_id": 1,
  "action": "block",
  "model_name": "vLLM",
  "action_type": "inference",
  "agent_id": "demo-agent-1",
  "tool_name": "vllm-inference",
  "input_summary": "generate(prompt=...)",
  "decision_reason": "Blocked by block-unauthorized-inference-servers",
  "details": {"tool": "vllm-inference"}
}
```

**Response** `201 Created` (`AuditLogOut`) — note the server-populated chain fields:

```json
{
  "id": 42,
  "mlbom_id": null,
  "policy_id": 1,
  "action": "block",
  "model_name": "vLLM",
  "action_type": "inference",
  "agent_id": "demo-agent-1",
  "tool_name": "vllm-inference",
  "input_summary": "generate(prompt=...)",
  "decision_reason": "Blocked by block-unauthorized-inference-servers",
  "hmac_hash": "9f2c1a8e7b4d...",
  "previous_hash": "3b8f0c2a1d5e...",
  "timestamp": "2026-07-27T11:31:00Z",
  "details": {"tool": "vllm-inference"},
  "chain_valid": null
}
```

**Verify the whole chain** in one call:

```bash
curl "http://localhost:8000/api/audit/logs?chain_verify=true"
```
```json
{
  "logs": [ { "id": 42, "...": "...", "chain_valid": true } ],
  "chain": {
    "valid": true,
    "total": 42,
    "broken_at": null,
    "first_id": 1,
    "last_id": 42
  }
}
```

> Tamper with any stored row (edit, delete, or reorder) and `chain.valid`
> becomes `false` with `broken_at` pointing at the first broken row.

---

### OPA / Rego — status, evaluate, sync

```bash
# Status of the loaded Rego policy bundle
curl http://localhost:8000/api/policies/opa-status

# Evaluate an ad-hoc workload context against the Rego rules
curl -X POST http://localhost:8000/api/policies/opa-evaluate \
  -H "Content-Type: application/json" \
  -d '{"model_name":"vLLM","has_governance_policy":false}'
```

**Request body** (`OpaEvaluateRequest`):

```json
{
  "model_name": "vLLM",
  "framework": "vllm",
  "workload_name": "default/llama-server",
  "cluster_name": "kind-aegis",
  "has_governance_policy": false,
  "gpu_spike": false,
  "has_unauthorized_oauth_token": false
}
```

**Response** (`OpaEvaluateResponse`):

```json
{
  "action": "block",
  "reason": "Unauthorized inference server with no governance policy.",
  "backend": "python-fallback",
  "signals": {"has_governance_policy": false}
}
```

```bash
# Manually re-load the Rego bundle from Git
curl -X POST http://localhost:8000/api/policies/opa-sync
```

---

### Compliance reports

```bash
curl -o report.pdf  http://localhost:8000/api/reports/compliance?format=pdf
curl -o report.html http://localhost:8000/api/reports/compliance?format=html
```

Reports include an executive summary, an EU AI Act checklist (articles 9, 10,
12, 14, 15, 52), and a NIST AI RMF function map (GOVERN / MAP / MEASURE /
MANAGE). The default format is HTML.

---

### Dashboard, metrics & WebSocket

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/dashboard` | Aggregate summary (+ recent_violations, score_trend, top_issue_types) |
| GET | `/api/dashboard/score-trend?days=30` | Daily compliance-score trend |
| GET | `/api/dashboard/timeline?days=7` | Scan history over the last N days |
| GET | `/api/dashboard/workloads?status=&limit=&offset=` | Workloads w/ status + pagination |
| GET | `/metrics` | Prometheus text exposition |
| WS | `/ws/policy-sync?agent_id=<id>` | Real-time policy updates to agents |

---

## Human-in-the-Loop (HITL) testing

Critical actions (`model_delete`, `prod_deploy`, `policy_change`, `data_export`)
are expected to create an approval request and block until an admin transitions
it to `approved`. The full workflow lives under `/api/approvals`.

> **Auth note:** with `AEGIS_AUTH_ENABLED=false` (the default in dev), every
> request is treated as `admin` and **no API key is required** — perfect for
> local testing. With auth **enabled**, approve/reject require the
> `X-AEGIS-API-Key: $AEGIS_ADMIN_API_KEY` header.

### 1. Request an approval (any user)

```bash
curl -X POST http://localhost:8000/api/approvals/request \
  -H "Content-Type: application/json" \
  -d '{
    "request_type": "prod_deploy",
    "resource_id": "MLBOM #1",
    "reason": "deploy llama3 to production",
    "details": {"cluster": "prod-us-east"}
  }'
```

**Request body** (`ApprovalRequestIn`):

```json
{
  "request_type": "prod_deploy",
  "resource_id": "MLBOM #1",
  "reason": "deploy llama3 to production",
  "details": {"cluster": "prod-us-east"}
}
```

**Response** `201 Created` (`ApprovalRequestOut`):

```json
{
  "id": 1,
  "request_type": "prod_deploy",
  "resource_id": "MLBOM #1",
  "reason": "deploy llama3 to production",
  "requested_by": "anonymous",
  "status": "pending",
  "approved_by": null,
  "approval_reason": null,
  "created_at": "2026-07-27T11:35:00Z",
  "approved_at": null,
  "details": {"cluster": "prod-us-east"}
}
```

### 2. Inspect the pending queue

```bash
curl http://localhost:8000/api/approvals/pending
```

Fetch a single request:

```bash
curl http://localhost:8000/api/approvals/1
```

### 3. Approve or reject (admin only)

```bash
# Approve
curl -X POST http://localhost:8000/api/approvals/1/approve \
  -H "Content-Type: application/json" \
  -d '{"reason": "ok to deploy"}'

# Reject
curl -X POST http://localhost:8000/api/approvals/1/reject \
  -H "Content-Type: application/json" \
  -d '{"reason": "needs security review first"}'
```

**Response** after approving (`ApprovalRequestOut`):

```json
{
  "id": 1,
  "request_type": "prod_deploy",
  "resource_id": "MLBOM #1",
  "reason": "deploy llama3 to production",
  "requested_by": "anonymous",
  "status": "approved",
  "approved_by": "admin",
  "approval_reason": "ok to deploy",
  "created_at": "2026-07-27T11:35:00Z",
  "approved_at": "2026-07-27T11:36:00Z",
  "details": {"cluster": "prod-us-east"}
}
```

> Trying to approve a request that is already `approved` or `rejected` returns
> `409 Conflict`. The endpoint itself does not perform the gated action —
> callers check `status` before proceeding, so the workflow composes with any
> operation.

---

## Tamper-evident audit trail

Every `POST /api/audit/log` is appended to an HMAC-SHA256 hash-chain:
`hmac_hash = HMAC(secret, previous_hash || canonical(entry))`. The secret
(`AEGIS_AUDIT_HMAC_SECRET`) lives only on the backend; agents submit raw events.

```bash
curl "http://localhost:8000/api/audit/logs?chain_verify=true"
# -> {"chain":{"valid":true,"total":N,...},"logs":[{...,"chain_valid":true}]}
```

Tampering with any stored row (or deleting/reordering one) breaks the chain at
that point and is reported via `chain.broken_at`.

---

## Real-time policy sync (WebSocket)

Agents connect to `ws://<backend>/ws/policy-sync?agent_id=<id>`. Any
create/update/delete on `/api/policies` broadcasts a `policy_update` message;
agents re-fetch `GET /api/policies?only_active=true` and re-initialize their
governance wrapper. The dashboard UI subscribes to the same stream to refresh
in real time.

---

## Dashboard UI (React + Vite + Tailwind + Recharts)

```bash
make dashboard-install    # one-time
make dashboard-dev        # http://localhost:5173 (proxies /api + /ws to :8000)
make dashboard-build      # production bundle in dashboard-ui/dist
```

The dashboard shows: top metrics (workloads / governed / violations / score), a
governance-score card with a 7-day trend chart, a discovered-workloads table
with status filtering (governed / pending / violation), recent policy
violations, the tamper-evident audit log with per-row chain-verification
badges, and a policy editor (create / edit / delete).

---

## OPA / Rego GitOps policy engine

Governance policies are authored as Rego in [`policies/policies.rego`](policies/policies.rego)
and loaded from Git on startup. When the `opa` binary is installed, the backend
evaluates natively; otherwise a built-in Python interpreter implements the same
decision rules. See [API reference → OPA](#opa--rego--status-evaluate-sync)
for status + ad-hoc evaluation.

---

## Alerting (Slack + Email)

`backend/src/alerting/` fires alerts on three events:

| Event | Trigger | Severity |
|-------|---------|----------|
| `policy_violation` | An agent action was blocked (`POST /api/audit/log`) | high |
| `shadow_ai` | A discovered workload has no governing policy | high |
| `low_score` | A scan scored below `GOVERNANCE_SCORE_ALERT_THRESHOLD` (default 50) | warning |

Configure channels via `.env` (`SLACK_WEBHOOK_URL`, `EMAIL_SMTP_*`,
`EMAIL_ALERT_TO`). With no channels configured, alerts are logged only (the
pipeline still runs in dev). Alert dispatch is best-effort and never blocks the
request path that triggered it.

---

## Prometheus metrics + Grafana

```bash
curl http://localhost:8000/metrics    # Prometheus text exposition
```

Metrics exposed: `aegis_total_workloads`, `aegis_governed_workloads`,
`aegis_governance_score`, `aegis_violations_total`, `aegis_audit_events_total`,
`aegis_scan_duration_seconds`, `aegis_ws_connections`, `aegis_shadow_ai_detections_total`,
`aegis_alerts_total`, `aegis_approvals_total`. Import
[`grafana/dashboards/aegis-dashboard.json`](grafana/dashboards/aegis-dashboard.json)
into Grafana for a pre-built dashboard.

---

## Advanced Shadow-AI detection

The heuristic scanner (`backend/src/detection/heuristic_scanner.py`) runs on
every webhook and flags:

- **GPU spikes** (sustained utilization ≥ 90% or ≥ 24 GPU-hours)
- **Unauthorized OAuth tokens** (Secrets matching `oauth_token` / `access_token`)
- **Known Shadow-AI images** (e.g. `anon-llm:latest`)

Findings are stored as critical-severity `ScanResult` entries and trigger alerts.

---

## Compliance reports

```bash
curl -o report.pdf  http://localhost:8000/api/reports/compliance?format=pdf
curl -o report.html http://localhost:8000/api/reports/compliance?format=html
```

Reports include an executive summary, an EU AI Act checklist (articles 9, 10,
12, 14, 15, 52), and a NIST AI RMF function map (GOVERN / MAP / MEASURE /
MANAGE).

---

## Helm chart (one-command K8s deployment)

```bash
helm install aegis ./helm/aegis -f my-values.yaml -n aegis-system --create-namespace
```

See [`helm/aegis/README.md`](helm/aegis/README.md) and [HELM.md](HELM.md) for
full configuration. The chart deploys backend (2 replicas, non-root,
healthchecks), dashboard UI (nginx), PostgreSQL StatefulSet, Ingress, Secrets,
and an optional Prometheus ServiceMonitor. Validate with `helm lint` and
`helm template`.

### Raw manifests (without Helm)

```bash
make deploy-k8s          # applies kubernetes/postgres + backend + k8s-aibom
make deploy-k8s-dry      # client-side dry run first
```

The `k8s-aibom` webhook sink points to
`http://backend.aegis-system.svc.cluster.local:8000/webhook/mlbom`.

---

## CI/CD (GitHub Actions)

- [`.github/workflows/ci.yml`](.github/workflows/ci.yml) — ruff lint, pytest
  (in-memory SQLite), TypeScript type-check + build, Helm lint + template,
  Docker build (backend + dashboard) on every push/PR.
- [`.github/workflows/cd.yml`](.github/workflows/cd.yml) — on `v*` tags: builds
  multi-arch images → pushes to GHCR, packages + pushes the Helm chart as OCI,
  renders staging manifests.

### Security hardening

- Backend Dockerfile runs as non-root user `aegis` (UID 10001) with `tini` as PID 1.
- Rate limiting via `slowapi` (enable with `AEGIS_RATE_LIMIT_ENABLED=true`).
- API-key RBAC for HITL approve/reject (enable with `AEGIS_AUTH_ENABLED=true`).

---

## Testing

```bash
make test                # full pytest suite (backend, Weeks 2-4)
make test-integration    # Week 2 end-to-end integration tests only
make test-week3          # Week 3 tests: audit chain, WS sync, dashboard, alerts
make dashboard-check     # TypeScript type-check (dashboard-ui)
make sdk-check           # TypeScript type-check (sdk-wrapper + demo agent)
make lint                # ruff lint (backend)
```

The integration tests (`backend/tests/test_integration.py` +
`test_week3.py` + `test_week4.py`) run against an **in-memory SQLite** database
(no Postgres required) and cover the full pipeline: webhook ingestion + auto
background scan, manual scan trigger, policy evaluation (block/allow/default),
dashboard structure, audit logging, **HMAC hash-chain verification (incl. a
tamper-detection test)**, **WebSocket policy-sync broadcast**, dashboard
score-trend + workload filtering/pagination, **alert dispatch** (policy
violation / shadow-AI / low-score), **OPA/Rego evaluation**, **HITL approval
workflow**, **Prometheus metrics**, **compliance report generation (PDF + HTML)**,
**heuristic Shadow-AI detection**, **Helm chart validation**, and migration
upgrade/downgrade.

To run the live Postgres migration test, point `TEST_DATABASE_URL` at a
writable Postgres:

```bash
TEST_DATABASE_URL=postgresql://aegis:aegis_password@localhost:5432/aegis_test \
  make test-integration
```

Manual smoke test against a running backend:

```bash
curl http://localhost:8000/health
curl http://localhost:8000/api/policies
curl "http://localhost:8000/api/policies/evaluate?model_name=vLLM"
curl http://localhost:8000/api/dashboard
curl -X POST http://localhost:8000/api/scan/1
```

---

## Configuration

All runtime settings live in [`.env.example`](.env.example) — copy it to `.env`
and adjust. The backend reads `DATABASE_URL` (preferred) or `DB_URL`.

| Group | Variables |
|-------|-----------|
| **Database** | `DATABASE_URL`, `DB_URL`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_HOST`, `POSTGRES_PORT` |
| **Backend** | `BACKEND_HOST`, `BACKEND_PORT`, `LOG_LEVEL`, `ENVIRONMENT` |
| **OpenA2A** | `OPENA2A_PATH`, `OPENA2A_TIMEOUT` |
| **Policy sync** | `POLICY_SYNC_INTERVAL` |
| **K8s webhook** | `WEBHOOK_SINK_URL` |
| **Demo agent** | `AEGIS_BACKEND_URL`, `AEGIS_AGENT_ID` |
| **Audit** | `AEGIS_AUDIT_HMAC_SECRET` |
| **Alerting** | `SLACK_WEBHOOK_URL`, `EMAIL_SMTP_HOST/PORT/USER/PASSWORD/FROM`, `EMAIL_ALERT_TO`, `EMAIL_SMTP_USE_TLS`, `GOVERNANCE_SCORE_ALERT_THRESHOLD` |
| **Dashboard** | `VITE_BACKEND_URL` (dev proxy only) |
| **OPA / GitOps** | `OPA_POLICY_PATH`, `OPA_PATH`, `OPA_SYNC_INTERVAL` |
| **Auth / RBAC** | `AEGIS_AUTH_ENABLED`, `AEGIS_ADMIN_API_KEY`, `AEGIS_USER_API_KEY` |
| **Rate limiting** | `AEGIS_RATE_LIMIT_ENABLED`, `AEGIS_RATE_LIMIT_DEFAULT` |

> Migrations are portable: JSON columns render as `JSONB` on PostgreSQL and
> `JSON` on SQLite, so `alembic upgrade head` runs on either dialect.

---

<a id="troubleshooting"></a>
## ⚠️ Troubleshooting common issues

### Port conflict — `8000` or `5173` already in use

The backend listens on **8000** and the Vite dev server on **5173** (Render
injects `PORT`, defaulting to 10000 on that platform). If a port is taken you'll
see `address already in use` / `EADDRINUSE`.

```bash
# Find what is holding the port
sudo lsof -i :8000          # macOS / Linux
# or
ss -lptn 'sport = :8000'    # Linux only

# Either stop the other process, or run Aegis on a different port:
BACKEND_PORT=8080 make run
cd dashboard-ui && VITE_BACKEND_URL=http://localhost:8080 npm run dev -- --port 5174
```

For Docker, map a different host port: `docker run -p 8080:8000 ...` and update
`AEGIS_BACKEND_URL` / `VITE_BACKEND_URL` to match.

### Database migration errors (Alembic)

**"Target database is not up to date"** — the DB schema is behind the
migrations. Stamp the current head and re-run:

```bash
cd backend
alembic current                 # see where the DB thinks it is
alembic stamp head              # mark the DB as at head (use only on a fresh/clean DB)
alembic upgrade head            # apply migrations
```

**"Can't locate revision identified by '<hash>'"** — the DB references a
revision that no longer exists in `alembic/versions/` (usually after a branch
rebase or a deleted migration). Re-stamp to a valid revision:

```bash
cd backend
alembic history                 # list valid revisions
alembic stamp <valid_revision>  # point the DB at a real revision
alembic upgrade head
```

**SQLite vs PostgreSQL type mismatches** — Aegis migrations render JSON columns
as `JSONB` on Postgres and `JSON` on SQLite. If you switch dialects mid-project,
drop the SQLite file (`rm aegis.db`) or the Postgres database and re-run
`alembic upgrade head` from scratch. Never point a production Postgres URL at a
DB previously migrated by SQLite.

**"Multiple heads are present"** — two migration branches diverged. Resolve
with a merge revision:

```bash
cd backend
alembic merge -m "merge branches" head1 head2
alembic upgrade head
```

### Minikube out-of-memory / pods stuck in `Pending`

Aegis + Postgres + the `k8s-aibom` controller need real headroom. If pods are
`Pending` with `Insufficient memory` / `FailedScheduling`:

```bash
kubectl -n aegis-system describe pod <pod-name> | grep -A5 Events

# Restart minikube with more resources
minikube delete
minikube start --cpus=4 --memory=6g --disk-size=20g

# Or lower the backend replica count + Postgres requests in your values file:
#   backend:
#     replicaCount: 1
#   postgres:
#     resources:
#       requests: { cpu: "100m", memory: "256Mi" }
helm upgrade aegis ./helm/aegis -n aegis-system -f my-values.yaml
```

If a pod is `CrashLoopBackOff`, check the logs before the crash:

```bash
kubectl -n aegis-system logs <pod-name> --previous
```

The most common cause is a missing or changed `AEGIS_AUDIT_HMAC_SECRET` (which
does not crash the pod but invalidates the chain) or a `DATABASE_URL` that
cannot reach Postgres.

### `opena2a` CLI not found / scans are "mocked"

This is expected when `OPENA2A_PATH` does not point at a real binary. Scans
store a mocked `ScanResult` (score 85, with install instructions) so the
pipeline stays functional. Install `opena2a`, set `OPENA2A_PATH`, and restart
the backend to enable real scans.

### WebSocket policy-sync not updating the dashboard

- Confirm the backend log shows `WS connection accepted` for the agent/dashboard.
- Browsers require `ws://` on `http://` origins and `wss://` on `https://`. If
  you serve the dashboard over HTTPS, proxy `/ws` to the backend over `wss://`.
- Policy CRUD broadcasts are fire-and-forget; if no client is connected the
  message is simply dropped (not an error)

---

## Contributing

Contributions are welcome! Please read the full **[CONTRIBUTING.md](CONTRIBUTING.md)** guide.

The short version:

```bash
make lint                 # ruff check src scripts tests   (backend lint)
make test                 # pytest -v                       (backend tests, in-memory SQLite)
make sdk-check            # tsc --noEmit                    (sdk-wrapper + demo agent)
make dashboard-check      # tsc --noEmit                    (dashboard-ui)
```

1. Fork & branch from `master` (`git checkout -b feat/my-feature`).
2. Add tests for any new endpoint in `backend/tests/`.
3. Make sure `make lint && make test && make sdk-check && make dashboard-check` is green.
4. Open a PR against `master` and reference the related issue.

By submitting a pull request you agree to the project's [CLA](CLA.md). New
source files should carry the header `Copyright (c) 2026 Hxeleon.` +
`SPDX-License-Identifier: Apache-2.0`.

**Reporting security issues:** please do **not** open a public GitHub issue.
Contact the maintainers privately so a fix can be coordinated before disclosure.

---

## License

Project Aegis is licensed under the **Apache License 2.0**. See
[`LICENSE`](LICENSE) for the full text.

```
Copyright (c) 2026 Hxeleon.

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.
```

