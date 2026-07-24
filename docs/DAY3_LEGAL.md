# Day 3 — Legal & License Check (IP Cleanliness)

**Status:** ✅ Complete

## Deliverables

| Deliverable | Location | Notes |
|---|---|---|
| Third-party license audit | `LICENSE_AUDIT.md` | All direct Python + npm deps with licenses; GPL-family highlighted. |
| Project license | `LICENSE` | **Apache-2.0** (permissive + patent grant, acquisition-friendly). |
| Copyright headers | every `.py/.ts/.tsx/.rego` source file | `Copyright (c) 2026 Project Aegis.` + `SPDX-License-Identifier: Apache-2.0` (59 files). |
| CLA | `CLA.md` | Contributor License Agreement (individual + corporate), signature block. |
| NDA template | `NDA_Template.pdf` | Mutual NDA, 11 sections + signatures. Generated with reportlab. |

## License audit summary

- **Project license:** Apache-2.0.
- npm subpackage licenses aligned to Apache-2.0 (`dashboard-ui`, `sdk-wrapper`, `demo-agents`).
- All direct deps permissive (MIT / BSD / Apache / BlueOak) **except** one GPL-family item:

### ⚠️ psycopg / psycopg-binary — LGPL-3.0-only
- Used as an **unmodified, pip-installed runtime dependency** (PostgreSQL driver).
- LGPL is weak copyleft covering the library only — using it via the standard
  dependency mechanism is permitted in an Apache-licensed app; users can replace
  the library. **No source disclosure of the Aegis codebase is triggered.**
- Mitigation options documented (accept + ship LGPL text, or swap to
  `pg8000` [MIT] / `asyncpg` [Apache-2.0] if zero GPL-family is required).
- **No AGPL / full GPL** dependencies anywhere.

## Verification after IP changes

- `ruff check src tests scripts` → clean; `ruff format --check` → clean.
- `pytest` → 65 passed, 1 skipped.
- `npm run check` (tsc) → clean; `npm test` → 6 passed; `npm run build` → ✓.
- `NDA_Template.pdf` → valid `%PDF-1.4`.

> Note: the NDA was generated programmatically (reportlab) rather than Google
> Docs, as no browser/Docs access is available in this environment. It is a
> clearly-marked template for counsel review.
