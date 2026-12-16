# QueryPilot

**Ask a database a question in plain English, and get back the SQL and the answer. Model-written SQL is never trusted.**

QueryPilot reads the database schema, asks an LLM (Groq, free tier) to write a query,
checks the query against a deterministic policy, and runs only the canonical checked SQL,
read-only. Every claim about accuracy comes from a versioned evaluation with a held-out split.

> **Live demo:** _not deployed yet_. Stack: **Vercel** (UI) → **Render** (FastAPI) → **Neon** (PostgreSQL, read-only role) + **Groq** (LLM), all free tier. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).
> **Live-model accuracy:** _not yet measured_ — see [Evaluation](#evaluation). Fixture runs are not accuracy.

## Why it is built this way

| Problem with typical NL-to-SQL demos | What QueryPilot does |
|---|---|
| LLM output is executed directly | SQLGlot parses it; only one read-only SELECT/UNION is allowed; the **re-generated canonical SQL** is what runs ([ADR 0004](docs/adr/0004-execute-canonical-validated-sql.md)) |
| Model can reach any table, or system catalogs | Allowlist = tables discovered from the database; `sqlite_*`, `pg_*`, `information_schema` always blocked ([ADR 0009](docs/adr/0009-schema-allowlist-and-public-demo-limits.md)) |
| Runaway queries | Row cap, OFFSET cap, function denylist, `mode=ro` SQLite connection, statement timeout |
| "95% accuracy" measured on its own few-shot examples | Leak-free prompt (enforced by a test), 60-question golden set with a **holdout** split, failure categories ([ADR 0008](docs/adr/0008-holdout-evaluation-and-real-dataset.md)) |
| Ambiguous questions silently guessed | Planner can return clarifying questions instead of SQL; scored as its own category |
| Public demo burns the free API quota | Per-visitor rate limit and a global daily budget |
| App connects with an all-powerful DB user | Neon role `querypilot_reader`: SELECT-only, read-only transactions, 5 s timeout; setup script proves writes fail ([ADR 0010](docs/adr/0010-split-deployment-neon-render-vercel.md)) |
| Answers are a wall of rows | Automatic bar chart for label + number results, CSV export, copyable SQL, assumptions shown |

## Architecture

```mermaid
flowchart LR
    B[Browser] -->|static UI| V[Vercel]
    B -->|HTTPS + CORS| R[Render: FastAPI]
    R -->|reader role| N[(Neon Postgres)]
    R --> G[Groq LLM]
```

Inside the API:

```mermaid
flowchart TD
    U[Browser / API client] --> RL[Rate limit + request validation]
    RL --> META[Schema introspection, cached -> allowlist]
    META --> PLAN[LLM planner, versioned prompt]
    PLAN -->|ambiguous / unanswerable| CLAR[Clarifying questions]
    PLAN --> GUARD[SQLGlot AST policy -> canonical SQL]
    GUARD -->|rejected| FIX[Bounded self-correction, max 2]
    FIX --> GUARD
    GUARD --> DB[Read-only execution with timeout]
    DB -->|error| FIX
    DB --> RESULT[SQL, rows, assumptions, diagnostics]
```

The policy is defence in depth, not proof that a query is harmless or correct. A
least-privilege, read-only database account remains the security boundary.

## Quick start (Windows, no API key needed)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env
uvicorn sqlsense.api.main:app --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000/>. Or double-click `setup_windows.bat`, then `run_sqlsense.bat`.

The default `.env` runs **fixture mode**: only the exact sample questions are answered, by
pre-written plans, to test the pipeline without a model. For open-ended questions put a free
Groq key in `.env` as `GROQ_API_KEY=...` and set `SQLSENSE_TEST_MODE=0`.

The database is the full [Chinook](https://github.com/lerocha/chinook-database) sample
(11 tables, 3,503 tracks, 412 invoices), bundled as `data/chinook.db` and rebuilt from source with
`python -m scripts.build_chinook_sqlite`. Locally that is the default database; in production
the same data lives in Neon, loaded by `python -m scripts.setup_neon`, and `DATABASE_URL` is the
read-only reader URL.

## API

- `GET /healthz` — process health only.
- `GET /readyz` — database answers a read-only `SELECT 1` (returns latency).
- `GET /v1/schema` — tables, columns and relationships the assistant can query.
- `POST /v1/query` — `{"question": "..."}` returns `sql`, `columns`, `rows`, `assumptions`,
  `confidence` (model-reported, **not calibrated**), `self_corrections`, `execution_mode`,
  `model`, `prompt_version`, `request_id`, `duration_ms`.
  - `422 clarification_required` with `clarifying_questions`
  - `422 unsafe_or_invalid_sql` / `query_execution_failed`
  - `429 rate_limited` / `daily_budget_exhausted` with `Retry-After`
  - raw database errors are logged server-side, never returned.

## Evaluation

```powershell
$env:SQLSENSE_TEST_MODE="0"; $env:GROQ_API_KEY="..."   # live model
python -m eval.run_eval --delay 2.5                     # all 60, paced for free-tier limits
python -m eval.run_eval --split holdout                 # the number to quote
```

Each report in `eval/results/` records the model, prompt version, dataset hash, first-pass vs
with-correction results by split and category, a failure breakdown and p50/p95 latency.
With `SQLSENSE_TEST_MODE=1` the report is labelled `deterministic_fixture_coverage`, scores only
the 22 dev questions that have fixtures, and **is not a model accuracy measurement**.

| Run | Model | Prompt | Dev | Holdout |
|---|---|---|---|---|
| _pending first live run_ | | `planner-v2` | | |

## Tests and quality gate

```powershell
$env:SQLSENSE_TEST_MODE="1"; pytest -q; ruff check .
```

CI runs lint, checks the database rebuild, runs the tests and the fixture evaluation, builds the
Vercel frontend, then builds the Docker image and smoke-tests it. PostgreSQL integration tests run
when `QUERYPILOT_TEST_POSTGRES_URL` points at a Neon reader URL; otherwise they are skipped.

## Known limits

- No authentication, tenancy, row/column-level authorization or PII masking: use only non-sensitive data.
- Rate-limit state is per process; cross-join explosions are bounded only by timeout and row cap.
- Self-correction can still produce a valid but wrong query; it is bounded and re-validated, not trusted.
- 60 hand-written questions on one schema is a small benchmark.

## Repository map

```text
sqlsense/agent/     planner (versioned prompt), fixtures, schema context
sqlsense/api/       FastAPI app, rate limiting
sqlsense/safety/    SQL AST policy
sqlsense/db.py      schema discovery and read-only execution
frontend/           static UI (Vercel): chart, CSV export, schema panel; build.mjs injects the API URL
render.yaml         Render blueprint for the API
data/               bundled Chinook SQLite DB and its PostgreSQL source
scripts/            SQLite build and Neon setup (data load + read-only role)
eval/               golden set (dev/holdout), scorer, runner
tests/              unit and SQLite integration tests
docs/               architecture, security, evaluation, testing, deployment, ADRs
```

## License

No license has been chosen yet. Add one before inviting reuse or contributions. The bundled
Chinook data is under its own license (see the header of `data/chinook_postgres.sql`).
