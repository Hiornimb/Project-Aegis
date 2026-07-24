# HELM.md — Project Aegis Helm Chart Guide

Production deployment guide for the `helm/aegis` chart. The chart deploys the
FastAPI **backend**, the React **dashboard** (nginx), and **PostgreSQL** as a
StatefulSet, with optional Ingress, TLS, OPA GitOps, and Prometheus
ServiceMonitor.

> For the short version, see [`helm/aegis/README.md`](helm/aegis/README.md).
> For a 4-command local quickstart, see the [5-Minute Quickstart](README.md#-5-minute-quickstart) in the root README.

---

## 1. Prerequisites

- Kubernetes 1.27+ (Minikube, Kind, EKS/GKE/AKS, …)
- Helm 3.12+
- `kubectl`
- A container registry hosting `aegis-backend` and `aegis-dashboard-ui` images
  (or build locally into Minikube/Kind — see §3.1)
- (Optional) an Ingress controller (nginx-ingress, Traefik, …) and a
  cert-manager issuer for TLS
- (Optional) Prometheus Operator for the ServiceMonitor

---

## 2. Chart at a glance

| Component | Kind | Replicas | Notes |
|---|---|---|---|
| Backend | `Deployment` | 2 | liveness + readiness probes, resource limits, non-root SCC, config-checksum rolling updates |
| Dashboard | `Deployment` | 2 | nginx-served SPA (disable with `dashboard.enabled=false` when using the single-container image) |
| PostgreSQL | `StatefulSet` + `Service` + PVC | 1 | disable with `postgres.enabled=false` to use an external DB |
| Secrets | `Secret` | — | `databaseUrl`, `auditHmacSecret`, `adminApiKey`, Slack/SMTP |
| Ingress | `Ingress` | — | optional, TLS supported |
| Monitoring | `ServiceMonitor` | — | optional, for Prometheus Operator |

`helm lint ./helm/aegis` → **0 failures.**

---

## 3. Installation

### 3.1 Local / Minikube / Kind (single-container image)

The root `Dockerfile` builds one image that serves the API **and** the dashboard
on port 8000, so you can disable the separate dashboard deployment:

```bash
minikube start --cpus=4 --memory=4g          # or: kind create cluster
eval "$(minikube docker-env)"
docker build -t aegis:0.4.0 .

helm install aegis ./helm/aegis -n aegis-system --create-namespace \
  --set backend.image.repository=aegis \
  --set backend.image.tag=0.4.0 \
  --set backend.image.pullPolicy=Never \
  --set dashboard.enabled=false \
  --set backend.secrets.auditHmacSecret="$(openssl rand -hex 32)"

kubectl -n aegis-system port-forward svc/aegis-backend 8000:8000
```

### 3.2 Production (values file)

Create `my-values.yaml` and never pass real secrets on the command line:

```yaml
global:
  imageRegistry: ghcr.io/yourorg            # or "" for local images
  imagePullSecrets:
    - name: regcred

backend:
  replicaCount: 3
  image:
    repository: ghcr.io/yourorg/aegis-backend
    tag: "0.4.0"
  env:
    environment: production
    authEnabled: "true"
    rateLimitEnabled: "true"
  secrets:
    databaseUrl: "postgresql://aegis:STRONG_PW@aegis-postgres:5432/aegis_governance"
    auditHmacSecret: "REPLACE_WITH_LONG_RANDOM_SECRET"
    adminApiKey: "REPLACE_WITH_ADMIN_KEY"
  opaPolicyConfigMap: aegis-opa-policies

postgres:
  enabled: true                 # set false + supply external databaseUrl above
  auth:
    password: "STRONG_PW"
  persistence:
    size: 50Gi
    storageClass: gp3

ingress:
  enabled: true
  className: nginx
  hosts:
    - host: aegis.example.com
      paths:
        - { path: /,     service: dashboard, port: 80 }
        - { path: /api,  service: backend,   port: 8000 }
        - { path: /ws,   service: backend,   port: 8000 }
  tls:
    - secretName: aegis-tls
      hosts:
        - aegis.example.com

monitoring:
  serviceMonitor:
    enabled: true
```

```bash
helm install aegis ./helm/aegis -f my-values.yaml -n aegis-system --create-namespace
```

> **Release-name note:** the Postgres Service is named `<release>-postgres`.
> The default `databaseUrl` assumes release name `aegis` (host `aegis-postgres`).
> For any other release name, override `backend.secrets.databaseUrl` to match
> `<release>-postgres`.

---

## 4. Production-readiness checklist

- [x] **Replicas** — backend + dashboard run ≥2 pods.
- [x] **Probes** — liveness (`/health`) + readiness (`/health/ready`) configured.
- [x] **Resources** — CPU/memory requests + limits on every container.
- [x] **Security context** — `runAsNonRoot`, non-root UID/GID 10001, `fsGroup`.
- [x] **Rolling updates** — `checksum/config` annotation triggers a rollout on env change.
- [x] **Secrets** — DB URL, HMAC secret, admin key, Slack/SMTP via a `Secret` resource (never plain `ConfigMap`).
- [x] **Persistence** — Postgres `StatefulSet` + PVC.
- [x] **Observability** — `/metrics` endpoint + optional `ServiceMonitor`.
- [x] **Configurable** — external DB, ingress, TLS, OPA GitOps, image pull secrets, node selector/tolerations/affinity.
- [ ] **You must override** all `backend.secrets.*` and `postgres.auth.password`.
- [ ] **You must set** ingress + TLS for a public deploy.
- [ ] **Backups** — schedule Postgres PVC/`pg_dump` backups (out of chart scope).

---

## 5. Configuration reference

| Key | Description | Default |
|-----|-------------|---------|
| `backend.replicaCount` | Backend pod count | `2` |
| `backend.image.{repository,tag,pullPolicy}` | Backend image | `ghcr.io/example/aegis-backend:0.4.0` / `IfNotPresent` |
| `backend.resources` | CPU/memory requests + limits | set |
| `backend.env.*` | App env (log level, OPA, rate limit, auth, …) | see `values.yaml` |
| `backend.secrets.databaseUrl` | PostgreSQL URL (**required**) | local default |
| `backend.secrets.auditHmacSecret` | HMAC secret for audit chain (**required**) | local default |
| `backend.secrets.adminApiKey` | Admin API key (HITL + policy mgmt) | `aegis-admin-dev-key` |
| `backend.opaPolicyConfigMap` | ConfigMap name for Rego bundle (GitOps) | `""` |
| `backend.healthcheck.*` | Probe path + timings | `/health`, 20s/15s |
| `dashboard.enabled` | Deploy the dashboard UI | `true` |
| `dashboard.replicaCount` | Dashboard pod count | `2` |
| `postgres.enabled` | Deploy embedded Postgres (else external) | `true` |
| `postgres.auth.{username,password,database}` | DB credentials | `aegis` / `aegis_password` / `aegis_governance` |
| `postgres.persistence.{enabled,size,storageClass}` | PVC config | `true` / `10Gi` / `""` |
| `ingress.enabled` | Create an Ingress | `false` |
| `ingress.tls` | TLS secrets + hosts | `[]` |
| `monitoring.serviceMonitor.enabled` | Prometheus ServiceMonitor | `false` |
| `monitoring.grafanaDashboard.enabled` | Provision Grafana dashboard | `false` |
| `podSecurityContext` / `securityContext` | Pod + container SCC | non-root 10001 |
| `nodeSelector` / `tolerations` / `affinity` | Scheduling | empty |

---

## 6. OPA / Rego GitOps

Mount the Rego bundle from a ConfigMap so policy changes flow through Git:

```bash
kubectl create configmap aegis-opa-policies \
  --from-file=policies.rego=policies/policies.rego -n aegis-system
# set backend.opaPolicyConfigMap: aegis-opa-policies in my-values.yaml
```

The backend re-loads the bundle on the `OPA_SYNC_INTERVAL` (default 300s) and on
`POST /api/policies/opa-sync`.

---

## 7. External PostgreSQL

```yaml
postgres:
  enabled: false
backend:
  secrets:
    databaseUrl: "postgresql://aegis:pw@mydb.internal:5432/aegis_governance"
```

---

## 8. Upgrades & rollback

```bash
helm upgrade aegis ./helm/aegis -f my-values.yaml -n aegis-system
# rollback a failed release
helm rollback aegis 1 -n aegis-system
```

The backend runs `alembic upgrade head` on start, so schema migrations apply
automatically on every rollout.

---

## 9. Validate the chart

```bash
helm lint ./helm/aegis -f my-values.yaml
helm template aegis ./helm/aegis -f my-values.yaml | kubectl apply --dry-run=client -f -
```

---

## 10. Uninstall

```bash
helm uninstall aegis -n aegis-system
kubectl delete pvc -l app.kubernetes.io/instance=aegis -n aegis-system   # optional: drop data
```
