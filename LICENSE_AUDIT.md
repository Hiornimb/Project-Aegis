# LICENSE_AUDIT.md — Third-Party License Audit

**Project:** Project Aegis
**Audit date:** 2026-07-24 (verified Day 3 — 2026-07-25)
**Project license:** Apache-2.0 (see [`LICENSE`](LICENSE))
**Audit scope:** direct dependencies declared in `backend/requirements.txt`,
`dashboard-ui/package.json`, `sdk-wrapper/package.json`, `demo-agents/package.json`.

> `backend/pyproject.toml` contains **only** `[tool.ruff]` lint/format
> configuration — it declares **no** runtime or dev dependencies and is
> therefore out of scope for license review.

> This is a **direct-dependency** audit. For a complete transitive picture, run
> `pip-licenses --from=mixed --with-system` (Python) and
> `npx license-checker --summary` (npm) in each package directory.

---

## ⚠️ GPL-family dependencies (REVIEW)

| Package | Version | License | Used as | Risk |
|---|---|---|---|---|
| **psycopg** | 3.3.4 | **LGPL-3.0-only** | PostgreSQL driver (runtime, unmodified, pip-installed) | Low |
| **psycopg-binary** | (via `psycopg[binary]`) | **LGPL-3.0-only** | Bundled-libpq wheel, dev/convenience install | Low |

### Analysis

`psycopg` (the PostgreSQL adapter) is the **only** GPL-family dependency in the
stack. It is licensed **LGPL-3.0-only** (declared via the PEP 639
`License-Expression` field).

LGPL is a **weak copyleft**: it covers the library itself, not the application
that uses it. Using an unmodified LGPL library as a dynamically-installed
dependency (the standard `pip install` / import mechanism) is **permitted** in a
proprietary or Apache-licensed application, provided:

1. The LGPL library remains a separate, replaceable work (users can swap it) —
   satisfied: it is an independent pip package.
2. The library's source and the LGPL-3.0 text are made available on request.
3. The library is not statically linked or modified (it is not).

This is the same basis on which the vast majority of commercial Python products
ship with psycopg2/psycopg3. **No source disclosure of the Aegis codebase is
triggered.**

### Mitigation options (if an acquirer requires zero GPL-family licenses)

- **Option 1 (recommended, zero code change):** accept LGPL usage as above and
  document the LGPL-3.0 obligations (ship `LGPL-3.0.txt`, note replaceability).
- **Option 2 (code change):** swap the driver for a permissively-licensed
  alternative:
  - `asyncpg` — **Apache-2.0** (async-only; would require async SQLAlchemy).
  - `pg8000` — **MIT** (pure-Python, drop-in for SQLAlchemy `postgresql+pg8000://`).
- **Option 3:** use `psycopg` (LGPL) in production but `psycopg` from source
  (still LGPL) — does not remove the license.

No AGPL or full GPL dependencies are present anywhere in the stack.

---

## Python dependencies (`backend/requirements.txt`)

| Package | Version | License |
|---|---|---|
| fastapi | 0.139.2 | MIT |
| uvicorn[standard] | 0.51.0 | BSD-3-Clause |
| websockets | 16.1.1 | BSD-3-Clause |
| pydantic | 2.13.4 | MIT |
| pydantic-settings | 2.14.2 | MIT |
| SQLAlchemy | 2.0.51 | MIT |
| psycopg[binary] | 3.3.4 | **LGPL-3.0-only** ⚠️ |
| alembic | 1.18.5 | MIT |
| python-dotenv | 1.2.2 | BSD-3-Clause |
| prometheus-client | 0.25.0 | Apache-2.0 AND BSD-2-Clause |
| reportlab | 5.0.0 | BSD-3-Clause |
| slowapi | 0.1.10 | MIT |
| pytest | 9.1.1 | MIT |
| httpx | 0.28.1 | BSD-3-Clause |
| ruff | 0.16.0 | MIT |

All permissive (MIT/BSD/Apache) **except** psycopg (LGPL).

---

## npm dependencies

### `dashboard-ui`
| Package | Version | License |
|---|---|---|
| react | 19.2.8 | MIT |
| react-dom | 19.2.8 | MIT |
| axios | 1.18.1 | MIT |
| recharts | 3.10.0 | MIT |
| vite | 8.1.5 | MIT |
| @vitejs/plugin-react | 6.0.4 | MIT |
| typescript | 7.0.2 | Apache-2.0 |
| tailwindcss | 4.3.3 | MIT |
| @tailwindcss/postcss | 4.3.3 | MIT |
| postcss | 8.5.22 | MIT |
| autoprefixer | 10.5.4 | MIT |
| vitest | 4.1.10 | MIT |
| jsdom | 29.1.1 | MIT |
| @testing-library/react | 16.3.2 | MIT |
| @testing-library/jest-dom | 7.0.0 | MIT |
| @types/react | 19.2.17 | MIT |
| @types/react-dom | 19.2.3 | MIT |

### `sdk-wrapper` (`@aegis/governance-wrapper`)
| Package | Version | License |
|---|---|---|
| governance-sdk | 0.19.0 | MIT |
| typescript (dev) | 7.0.2 | Apache-2.0 |
| rimraf (dev) | 6.1.3 | BlueOak-1.0.0 (permissive) |
| @types/node (dev) | 26.1.1 | MIT |

### `demo-agents` (`@aegis/demo-agent`)
| Package | Version | License |
|---|---|---|
| langchain | 1.5.3 | MIT |
| governance-sdk | 0.19.0 | MIT |
| ts-node (dev) | 10.9.2 | MIT |
| typescript (dev) | 7.0.2 | Apache-2.0 |
| @types/node (dev) | 26.1.1 | MIT |

All permissive. `BlueOak-1.0.0` (rimraf) is a modern permissive license.

---

## License compatibility summary

- **Project license:** Apache-2.0 — permissive, patent grant, acquisition-friendly.
- All direct dependencies are permissive (MIT / BSD / Apache / BlueOak) **except**
  psycopg (LGPL-3.0-only), used as an unmodified dynamic dependency.
- No AGPL/GPL-3.0/copyleft-infecting dependencies.
- All licenses are compatible with a closed-source or open-source acquisition.

## Recommended ongoing controls

1. Add `pip-licenses` to CI to fail on any new GPL/AGPL dependency.
2. Add `license-checker` (npm) to CI for the frontend packages.
3. Keep the `LICENSE` file and per-file copyright headers in sync.
4. Maintain the CLA (`CLA.md`) for all external contributors.
