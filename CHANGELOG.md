# Changelog

## 0.4.0 — 2026-12-16

Deployment (Neon → Render → Vercel, ADR 0010)
- `scripts/setup_neon.py`: loads Chinook into Neon, creates the SELECT-only `querypilot_reader` role (read-only transactions, 5 s timeout) and verifies writes are refused.
- `render.yaml` blueprint for the FastAPI container; secrets are dashboard-only.
- UI moved to `frontend/` as a static Vercel site; `build.mjs` injects the https API origin.
- CORS restricted to `SQLSENSE_CORS_ORIGINS`; configurable trusted proxy hops for rate limiting.
- `/readyz` database readiness endpoint; schema metadata cache (default 300 s).
- PostgreSQL results are JSON-friendly (NUMERIC to number, dates to ISO text).
- Gold SQL is transpiled to PostgreSQL for evaluation on Neon; optional Postgres integration tests.
- Removed the Vercel Python entrypoint for the API.

Product
- Automatic bar chart for label + number results, CSV export with formula-injection protection, copy-SQL button.

## 0.3.0 — 2026-12-16

Security
- Allow UNION / INTERSECT / EXCEPT queries (previously all rejected) and check every SELECT inside them.
- Reject system catalogs; enforce an allowlist of tables discovered from the database.
- Extend the function denylist (current_setting, set_config, randomblob, zeroblob, file and sleep functions) and match it case-insensitively.
- Cap OFFSET at 10,000; open SQLite query connections in `mode=ro`.
- Add a per-client rate limit and a global daily query budget (HTTP 429 with Retry-After).

Evaluation
- Bundle the full Chinook dataset (`data/chinook.db`) with a reproducible build script; it is the default database.
- Remove golden-set questions and SQL from the live prompt; versioned leak-free prompt (`planner-v2`) with a test enforcing it.
- Golden set v2: 60 questions in dev/holdout splits, including date, ranking, window, set-operation and unanswerable categories; every gold query must return rows.
- Scorer tolerates extra columns and float noise and reports failure reasons; reports first-pass vs with-correction results and latency percentiles.

Fixes
- Self-correction in fixture mode no longer requires an API key.
- Correction retries now send the latest failed SQL, not the original.

Product and operations
- `/v1/schema` endpoint and a schema panel in the UI; assumptions and timings shown with results; clear 429 and planner-error messages.
- Dockerfile for Hugging Face Spaces / Render; CI adds lint, a database rebuild check and a container smoke test.
- Explicit ruff rule set; lint clean. Planning documents for unbuilt features moved to `docs/archive/`.

## 0.2.0 — 2026-12-01

- Execute the canonical SQL returned by AST validation.
- Enforce single-statement SELECT policy, reject selected dangerous constructs and clamp LIMIT values.
- Revalidate SQL at the database execution boundary.
- Add SQLite query-only mode and query deadline; add PostgreSQL read-only transaction and statement timeout.
- Discover tables, columns and foreign keys dynamically for SQLite and PostgreSQL.
- Move schema discovery out of API import time and perform it per request.
- Add request constraints, stable error codes, request IDs and basic duration logging.
- Make deterministic fixture mode explicit in API and evaluation output.
- Replace DB-dependent PostgreSQL-only unit tests with temporary SQLite integration tests.
- Fix evaluation result comparison to ignore aliases and respect ORDER BY when present.
- Remove CI commands that silently ignore failures.
- Render browser error messages and result cells using text nodes.
- Remove secrets, virtual environments, caches, Git internals and local databases from the distributable archive.
