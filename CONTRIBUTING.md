# Contributing to Project Aegis

First off — thank you for taking the time to contribute! 🛡️

Project Aegis is an open-source AI governance platform. This document explains
how to set up a development environment, run the linters and tests, and submit
a pull request that can be merged quickly.

> By submitting a pull request you agree to the project's
> [CLA](CLA.md). All contributions are licensed under the
> [Apache License 2.0](LICENSE).

---

## 1. Development setup

### Prerequisites

| Tool | Minimum version |
|------|-----------------|
| Python | 3.11+ |
| Node.js | 20+ |
| Docker + Docker Compose | 24.0+ / Compose v2 |
| PostgreSQL | 16 (or use the bundled Docker container) |
| Git | 2.30+ |

### One-time bootstrap

```bash
git clone https://github.com/Hyelzor/Project-Aegis.git
cd Project-Aegis
cp .env.example .env            # then edit .env (see README → Configuration)
make install                    # pip + npm installs for backend, SDK, demo, dashboard
make migrate                    # apply Alembic migrations
make seed                       # seed default governance policies
```

For day-to-day work you can run the backend against SQLite (no Postgres needed):

```bash
DB_URL=sqlite:///./aegis.db make migrate
DB_URL=sqlite:///./aegis.db make run
```

---

## 2. Linting

The backend is linted with [`ruff`](https://docs.astral.sh/ruff/).

```bash
make lint                       # ruff check src scripts tests
# fix auto-fixable issues:
cd backend && ruff check --fix src scripts tests
```

There is no Python formatter configured by default; if you use `black`, the
project's line length is **100** (`ruff` enforces `E501` at 100). TypeScript is
type-checked (no separate formatter):

```bash
make sdk-check                  # tsc --noEmit (sdk-wrapper + demo-agents)
make dashboard-check            # tsc --noEmit (dashboard-ui)
```

Please make sure `make lint && make sdk-check && make dashboard-check` is clean
before pushing.

---

## 3. Testing

All backend tests run against an **in-memory SQLite** database — no Postgres
required.

```bash
make test                       # full pytest suite (Weeks 2-4)
make test-integration           # Week 2: webhook + scan + policy pipeline
make test-week3                 # Week 3: audit chain, WS sync, dashboard, alerts
```

To run a single test file or test:

```bash
cd backend && pytest tests/test_integration.py -v
cd backend && pytest tests/test_week3.py::test_audit_chain_verify -v
```

To run the live Postgres migration test, point `TEST_DATABASE_URL` at a writable
Postgres instance:

```bash
TEST_DATABASE_URL=postgresql://aegis:aegis_password@localhost:5432/aegis_test \
  make test-integration
```

CI (`.github/workflows/ci.yml`) runs the same suite on every push and PR, so
run `make test` locally before opening a PR.

---

## 4. Submitting a pull request

1. **Fork** the repository and create a feature branch from `master`:
   ```bash
   git checkout -b feat/my-feature
   ```
2. **Write code + tests.** New endpoints must have integration tests in
   `backend/tests/`. Keep the audit chain, WebSocket sync, and policy
   semantics intact.
3. **Run the gates locally:**
   ```bash
   make lint && make test && make sdk-check && make dashboard-check
   ```
4. **Commit** with a clear message. We follow Conventional Commits-lite:
   ```
   feat(policies): add region-scoped allow rule
   fix(audit): preserve chain order on concurrent inserts
   docs(readme): expand troubleshooting section
   ```
5. **Open a PR** against `master`. Fill in the PR template and link any
   related issue. Reference the CLA — a maintainer will review.

### What we look for in review

- No secrets or credentials in code, env files, or commits.
- Copyright header (`Copyright (c) 2026 Hxeleon.` +
  `SPDX-License-Identifier: Apache-2.0`) on new source files.
- Migrations are reversible (provide both `upgrade` and `downgrade`).
- Public API changes are documented in the README and reflected in tests.

---

## 5. Reporting security issues

**Do not open a public GitHub issue for security vulnerabilities.** Instead,
email the maintainers privately so a fix can be coordinated before disclosure.

---

## 6. Code of conduct

Be respectful and constructive. Harassment of any kind will not be tolerated.
We aim to keep this a welcoming community for contributors of all backgrounds
and experience levels.

Thank you for helping make AI governance provable. 🛡️
