# Project Aegis — Helm Chart

One-command Kubernetes deployment of the full Aegis governance stack:
backend (FastAPI), dashboard UI (nginx), and PostgreSQL.

## Quick start

```bash
# 1. Create a values override with your secrets.
cat > my-values.yaml <<EOF
backend:
  secrets:
    databaseUrl: "postgresql://aegis:strongpass@aegis-postgres:5432/aegis_governance"
    auditHmacSecret: "REPLACE_WITH_LONG_RANDOM_SECRET"
    adminApiKey: "REPLACE_WITH_ADMIN_KEY"
    slackWebhookUrl: ""        # optional
  env:
    environment: production
    authEnabled: "true"
    rateLimitEnabled: "true"

postgres:
  auth:
    password: "strongpass"

ingress:
  enabled: true
  className: nginx
  hosts:
    - host: aegis.example.com
      paths:
        - path: /
          service: dashboard
          port: 80
        - path: /api
          service: backend
          port: 8000
        - path: /ws
          service: backend
          port: 8000

monitoring:
  serviceMonitor:
    enabled: true
EOF

# 2. Install.
helm install aegis ./helm/aegis -f my-values.yaml -n aegis-system --create-namespace

# 3. Verify.
kubectl -n aegis-system get pods
kubectl -n aegis-system port-forward svc/aegis-dashboard 8080:80
# → open http://localhost:8080
```

## Configuration

| Key | Description | Default |
|-----|-------------|---------|
| `backend.replicaCount` | Backend pod count | `2` |
| `backend.image.tag` | Backend image tag | `0.4.0` |
| `backend.secrets.databaseUrl` | PostgreSQL URL (**required**) | `""` |
| `backend.secrets.auditHmacSecret` | HMAC secret for audit chain (**required**) | `""` |
| `backend.env.authEnabled` | Enable API-key auth | `false` |
| `backend.env.rateLimitEnabled` | Enable rate limiting | `false` |
| `backend.opaPolicyConfigMap` | ConfigMap name for Rego policies (GitOps) | `""` |
| `dashboard.enabled` | Deploy the dashboard UI | `true` |
| `postgres.enabled` | Deploy embedded Postgres | `true` |
| `ingress.enabled` | Create an Ingress | `false` |
| `monitoring.serviceMonitor.enabled` | Create a Prometheus ServiceMonitor | `false` |

## GitOps OPA policies

Mount the Rego bundle from a ConfigMap so policy changes flow through Git:

```bash
kubectl create configmap aegis-opa-policies \
  --from-file=policies.rego=policies/policies.rego -n aegis-system

# In my-values.yaml:
# backend:
#   opaPolicyConfigMap: aegis-opa-policies
```

## Validate the chart

```bash
helm lint ./helm/aegis -f my-values.yaml
helm template aegis ./helm/aegis -f my-values.yaml | kubectl apply --dry-run=client -f -
```

## Uninstall

```bash
helm uninstall aegis -n aegis-system
kubectl delete pvc -l app.kubernetes.io/instance=aegis -n aegis-system  # optional: drop data
```
