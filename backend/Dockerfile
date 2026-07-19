# syntax=docker/dockerfile:1.7
FROM python:3.11-slim AS base

ENV PYTHONDONTWRITEBYTEDE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# System deps: psycopg needs libpq; curl for healthchecks; git for OPA GitOps
# policy sync; tini for proper signal handling as PID 1.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libpq5 curl git tini \
    && rm -rf /var/lib/apt/lists/* \
    # Create a non-root user/group for the backend process.
    && groupadd --system --gid 10001 aegis \
    && useradd --system --uid 10001 --gid aegis --no-create-home --home-dir /app aegis

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . /app

# Ensure the app dir is owned by the non-root user.
RUN chown -R aegis:aegis /app

USER aegis

EXPOSE 8000

# tini reaps zombie processes and forwards signals properly.
ENTRYPOINT ["/usr/bin/tini", "--"]

# Default command: run migrations, seed default policies, then start uvicorn.
# Overridable via docker-compose `command:`.
CMD ["sh", "-c", "alembic upgrade head && python -m scripts.seed_policies && uvicorn src.main:app --host 0.0.0.0 --port 8000"]

# Healthcheck hits the /health liveness endpoint.
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
    CMD curl -fsS http://localhost:8000/health || exit 1
