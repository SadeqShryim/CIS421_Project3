# Project Plan and Verification

Deadline: Monday, November 30, 2026, 11:59 PM ET. Presentation: Tuesday, December 1.

## Work packages

| # | Package | Output | Depends on |
|---|---|---|---|
| 1 | Environment | `docker-compose.yml`, `.env.example`, `scripts/init_env.sh` | none |
| 2 | Schema | `sql/01_schema.sql` (frozen once the mapping was agreed; later changes need a DECISIONS.md entry) | ER design |
| 3 | Build script | `scripts/run_all.sh`, `scripts/reset_db.sh` | 1 |
| 4 | Sample data | `scripts/gen_data.py` -> `sql/03_data.sql` | 2 |
| 5 | Queries | `tests/expected_outcomes.md` (first), then `sql/04_queries.sql`, `tests/golden/` | 4 |
| 6 | Security and integrity tests | `sql/02_security.sql`, `sql/05_constraint_tests.sql`, `sql/06_security_tests.sql`, `docs/security.md` | 2, 4 |
| 7 | Diagrams | `diagrams/` (Chen ER, overview, relational schema) | 2 |
| 8 | Requirements and mapping | `docs/requirements.md`, `docs/mapping.md` | 2 |
| 9 | Report, slides, demo guide | `report/`, `slides/`, `DEMO.md` | 5, 6, 7, 8 |

Packages 5 to 8 were worked on in parallel once the schema and data were fixed; package 9 was assembled last from their outputs.

## Verification

- `scripts/run_all.sh` rebuilds the database from an empty volume and exits non-zero on any SQL error, any query result that differs from its golden file, any constraint test that does not raise exactly the expected MySQL error, any privilege test that behaves differently than stated, or a live-demo file that does not reproduce its golden result as the demo account.
- Each query's expected answer is written in `tests/expected_outcomes.md` before the query; a golden file is accepted only when the output matches it.
- The report and the slides are generated from the repository (requirements, mapping, diagrams, results files), so their numbers cannot drift from the database.
- Before submission: one full run from a clean volume, a secret scan of the git history (`bash scripts/gitleaks.sh history`), and an end-to-end review against the assignment checklist.

## Conventions

- Fixed as-of date `2026-11-20` (`SET @as_of`); no statement uses `NOW()` or `CURDATE()`.
- Prices, weights and share counts are illustrative only. People are fictional (`@example.com`, 555-01xx phone numbers).
- Writing: plain academic tone, Elmasri/Navathe terminology, no em dashes.
