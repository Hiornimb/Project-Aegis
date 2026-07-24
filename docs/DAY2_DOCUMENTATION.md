# Day 2 — Documentation & Installation Guide

**Status:** ✅ Complete

## Deliverables

| Deliverable | Location | Notes |
|---|---|---|
| 5-Minute Quickstart | `README.md` (§ ⚡ 5-Minute Quickstart) | Two paths: **Docker Compose** (2 cmds, full stack) and **Minikube/Kind + Helm** (4 cmds, single-container image). |
| Architecture diagram | `ARCHITECTURE.svg` | Vector SVG: Frontend → Backend → k8s-aibom Controller → PostgreSQL → OpenA2A, plus OPA/Rego, HMAC audit, WebSocket sync. Linked from README. |
| Helm guide | `HELM.md` | Production guide: install, values reference, production-readiness checklist, external DB, ingress+TLS, OPA GitOps, upgrades/rollback, validation, uninstall. |
| Swagger /docs | `GET /docs` (FastAPI auto-gen) | Verified live: HTTP 200; `/openapi.json` exposes 25 paths; `/redoc` 200. |

## Helm chart production-readiness fixes

- **Bug fixed:** default `backend.secrets.databaseUrl` pointed at host `postgres`
  with password `changeme`, but the chart's Postgres Service is `aegis-postgres`
  and default password `aegis_password` — the backend could never connect with
  defaults. Corrected to a self-consistent default
  (`postgresql://aegis:aegis_password@aegis-postgres:5432/aegis_governance`).
- Removed dummy Slack/SMTP credentials from defaults (empty = disabled), matching `.env.example`.
- `helm lint ./helm/aegis` → **0 failures**; `helm template` confirms Service/DB-host consistency.

## README updates

- Added prominent 5-Minute Quickstart near the top.
- Updated Tech Stack table to reflect upgraded frontend (React 19, Vite 8, Tailwind 4, Recharts 3).
- Linked `ARCHITECTURE.svg` under the ASCII architecture diagram.

## Verification

```
GET /health        → {"status":"ok"}
GET /openapi.json  → title "Project Aegis — AI Governance Platform", version 0.4.0, 25 paths
GET /docs          → 200  (Swagger UI)
GET /redoc         → 200
helm lint          → 1 chart(s) linted, 0 failed
```
