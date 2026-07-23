# syntax=docker/dockerfile:1.7
#
# Project Aegis — single-container production image.
#
# Stage 1 builds the React dashboard; Stage 2 builds the FastAPI backend and
# embeds the dashboard's static bundle so one process serves both the API and
# the UI on a single origin. This is the image used by Render (one Web Service
# + one PostgreSQL database) so there is no CORS, no second service to keep
# awake, and one public URL (e.g. https://aegis.onrender.com).
#
# Build context = repository root:
#   docker build -t project-aegis .
#   docker run -p 8000:8000 -e DATABASE_URL=... project-aegis

# ---------------------------------------------------------------------------
# Stage 1 — build the Vite dashboard
# ---------------------------------------------------------------------------
FROM node:20-alpine AS dashboard-build
WORKDIR /dashboard

# Install deps first for layer caching. package-lock.json is committed.
COPY dashboard-ui/package.json dashboard-ui/package-lock.json ./
RUN npm ci --no-audit --no-fund

# Copy sources and build. The bundle uses relative /api paths (same-origin),
# so no build-time backend URL is needed.
COPY dashboard-ui/ ./
RUN npm run build
# Output: /dashboard/dist (index.html + assets/)

# ---------------------------------------------------------------------------
# Stage 2 — backend runtime + embedded dashboard
# ---------------------------------------------------------------------------
FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    # Tell the backend to serve the embedded dashboard bundle.
    AEGIS_STATIC_DIR=/app/static

WORKDIR /app

# System deps: libpq for psycopg, curl for healthchecks, git for OPA GitOps
# policy sync, tini for proper signal handling as PID 1.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libpq5 curl git tini \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 aegis \
    && useradd --system --uid 10001 --gid aegis --no-create-home --home-dir /app aegis

# Python deps (cached unless requirements change).
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Backend source.
COPY backend/ ./

# OPA/Rego policy bundle (loaded from OPA_POLICY_PATH=policies/policies.rego).
COPY policies/ /app/policies/

# Embed the built dashboard so FastAPI's StaticFiles mount can serve it.
COPY --from=dashboard-build /dashboard/dist /app/static

# Default runtime config (overridable via env at deploy time).
ENV ENVIRONMENT=production \
    LOG_LEVEL=info \
    OPENA2A_PATH=/opt/opena2a/opena2a \
    OPENA2A_TIMEOUT=120

RUN chown -R aegis:aegis /app

USER aegis
EXPOSE 8000

# tini reaps zombies and forwards signals properly.
ENTRYPOINT ["/usr/bin/tini", "--"]

# Migrate, seed default policies, then serve API + dashboard from one process.
# Render injects PORT (default 10000) for Web Services; fall back to 8000 for
# local `docker run`. Binding 0.0.0.0 is required by Render.
CMD ["sh", "-c", "alembic upgrade head && python -m scripts.seed_policies && uvicorn src.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

# Render ignores Dockerfile HEALTHCHECK (it uses render.yaml healthCheckPath),
# but this keeps `docker run` healthy locally. Shell form so ${PORT} expands.
HEALTHCHECK --interval=15s --timeout=5s --start-period=40s --retries=5 \
    CMD curl -fsS "http://localhost:${PORT:-8000}/health" || exit 1
