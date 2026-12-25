# QueryLens.//,/..............,...,.\]

**Ask your database a question in plain English. Get the answer, a chart, the exact SQL, and proof that it was safe to run.**

![QueryLens answering "Which 10 artists earned the most revenue?" with a bar chart, the safety trace and the model's assumptions](docs/screenshots/answer-chart.png)

### ▶ [Try it live: query-lens-faraz-mubeens-projects.vercel.app](https://query-lens-faraz-mubeens-projects.vercel.app)

No sign-up. Ask anything about the Chinook music store (customers, invoices, artists, tracks), or try the safety test chip that asks it to delete data.

> **Stack:** Vercel (UI) → Render (API, Docker) → Neon (PostgreSQL, read-only role) + Groq (LLM), all on free tiers. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).
>
> **First request may take ~50 s:** the free Render instance sleeps after 15 idle minutes. Groq's free tier allows about 100 requests a day per model, so on a busy day the app falls back to a second model, then answers "busy, try again".
>
> **Measured accuracy:** 53 / 60 (88%) on a 60-question golden set, **27 / 30 on the holdout split**, with `openai/gpt-oss-120b`. [How it was measured](#evaluation), including the numbers before a scorer fix.

## The problem

In most companies the people with questions ("which region sold most last quarter?") are not the
people who can write SQL. They file a ticket and wait for an analyst, or they export a CSV and
guess. Text-to-SQL tools promise to fix this, but most demos have two problems that make them
unusable on real data:

1. **They run whatever SQL the model writes.** One `DELETE`, one query against system tables, or
   one runaway join, and the database is at risk.
2. **You cannot tell whether the answer is right.** The SQL is hidden and accuracy claims come
   from the examples the prompt was tuned on.

QueryLens is built around those two problems: model output is treated as untrusted input, every
answer shows its work, and accuracy is measured on questions the prompt has never seen.

## What it does

| | |
|---|---|
| **Plain-English questions** | Type a question; QueryLens reads the live schema, plans one SQL query and runs it. |
| **Answers, not just rows** | A one-line answer ("Highest total revenue: Iron Maiden with 138.6"), an automatic bar chart for label + number results, a table, CSV export. |
| **Shows its work** | The exact SQL that ran, the model that wrote it, the assumptions it made ("revenue = unit_price × quantity") and every check it passed. |
| **Refuses unsafe requests** | Only read-only `SELECT` on known tables can run. "Delete all customers" never reaches the database. |
| **Asks instead of guessing** | Vague questions ("which customers are the most valuable?") come back with clarifying questions. |
| **Shareable** | Every answer has a link that re-runs the question (`?q=…&view=sql`). Recent questions are kept in the browser. |
| **Survives free-tier limits** | If Groq rate-limits the primary model, the planner falls over to a second and third free model, then tells the user when to retry. |

<table>
<tr>
<td width="50%"><img src="docs/screenshots/answer-sql.png" alt="SQL tab showing the validated canonical SQL with the added LIMIT 200"></td>
<td width="50%"><img src="docs/screenshots/safety.png" alt="A request to delete all customers is answered with a clarifying question instead of SQL"></td>
</tr>
<tr>
<td>The SQL tab shows the canonical SQL after validation: the exact statement that ran.</td>
<td>"Delete all customers" is not executed. The guard would also block a write if the model produced one.</td>
</tr>
<tr>
<td><img src="docs/screenshots/home.png" alt="Start page with example questions, how-it-works steps and the database explorer"></td>
<td><img src="docs/screenshots/mobile.jpg" alt="QueryLens answering on a phone-sized screen" width="260"></td>
</tr>
<tr>
<td>Start page: example questions, schema explorer, guarantees.</td>
<td>Responsive layout; the chart is drawn at the screen's width.</td>
</tr>
</table>

## How a question is answered

```mermaid
flowchart TD
    Q[Question] --> RL[Rate limit + request validation]
    RL --> META[Schema introspection, cached: table allowlist]
    META --> PLAN[LLM planner, versioned prompt planner-v2]
    PLAN -->|ambiguous or unanswerable| CLAR[Clarifying questions]
    PLAN --> GUARD[SQLGlot AST policy, canonical SQL]
    GUARD -->|rejected| FIX[Bounded self-correction, max 2]
    FIX --> GUARD
    GUARD --> DB[Read-only role, 5 s timeout, 200-row cap]
    DB -->|error| FIX
    DB --> ANS[Answer, chart, SQL, assumptions, trace]
```

```mermaid
flowchart LR
    B[Browser] -->|static UI| V[Vercel]
    B -->|HTTPS + CORS| R[Render: FastAPI in Docker]
    R -->|querypilot_reader role| N[(Neon PostgreSQL)]
    R --> G[Groq: gpt-oss-120b, fallbacks]
```

## Why it is safe to point at a database

Safety is in layers, and none of them depend on the model behaving:

| Layer | What it enforces |
|---|---|
| **AST policy** ([ADR 0001](docs/adr/0001-safety-guard-deterministic.md), [0009](docs/adr/0009-schema-allowlist-and-public-demo-limits.md)) | SQLGlot parses the query. One statement; only `SELECT` / `UNION`; no `INTO`, locks, writes or DDL; tables must be in the schema allowlist; `pg_*`, `sqlite_*`, `information_schema` blocked; dangerous functions (`pg_sleep`, `pg_read_file`, `set_config`, `dblink`…) denied; `OFFSET` capped. |
| **Canonical SQL** ([ADR 0004](docs/adr/0004-execute-canonical-validated-sql.md)) | The SQL that runs is regenerated from the checked tree, with `LIMIT 200` added. The model's text is never executed. |
| **Database role** ([ADR 0010](docs/adr/0010-split-deployment-neon-render-vercel.md)) | The app connects as `querypilot_reader`: `SELECT` grants only, `default_transaction_read_only = on`, `statement_timeout = 5s`, 20 connections. The setup script proves that writes fail. |
| **Public-demo limits** | Per-visitor rate limit, a shared daily budget, and a model fallback chain, so one visitor cannot use up the free quota. |

The AST policy is defence in depth, not a proof that a query is harmless. The read-only role is
the security boundary. Details: [docs/SECURITY.md](docs/SECURITY.md).

## Evaluation

60 hand-written questions over the full Chinook database, in a **dev** split (may be read while
improving the prompt) and a **holdout** split (never used for tuning). Categories include joins,
multi-joins, self-joins, nested queries, dates, ranking, window functions, set operations,
ambiguous questions (the right answer is a clarifying question) and unanswerable ones. The
prompt's few-shot examples use an unrelated retail schema, and a test checks that no golden
question or SQL leaks into it.

A prediction passes when its **result** matches the gold result when both run on the same database:
aliases, column order and extra columns do not matter; row order matters only when the question
asks for one.

| Run (PostgreSQL on Neon, 2026-12-21) | Model | Dev | Holdout | All |
|---|---|---|---|---|
| Scorer v2 | `openai/gpt-oss-120b` | 13 / 30 | 20 / 30 | 33 / 60 |
| **Same predictions, scorer v3** | `openai/gpt-oss-120b` | **26 / 30** | **27 / 30** | **53 / 60 (88%)** |

**Why there are two rows.** The first run looked poor. Reading all 27 failures showed that 20
were the scorer's fault, not the model's: it demanded a fixed row order for questions that never
asked for one, it failed correct answers whose tied rows came back in a different order (SQL does
not define the order of ties), it treated the text `'2021'` and the number `2021` as different,
and it rejected "full name" answered as one column. The fix ([ADR 0011](docs/adr/0011-order-intent-and-tie-aware-scoring.md))
follows rules taken from the question wording and SQL semantics, applies them to dev and holdout
alike, and has a regression test for each rule. The same saved predictions were then re-executed
with `python -m eval.rescore`: no new model calls, so the model's output did not change. Both
reports are in [`eval/results/`](eval/results/).

**The 7 real failures:** answering 3 vague questions instead of asking (e.g. "Which employees
perform best?"), `ILIKE` where the gold used case-sensitive `LIKE`, returning distinct track names
instead of one row per invoice line, a month returned as a date, and a missing requested column.

Latency was 7.8 s at p50 and 10.5 s at p95 per question during the evaluation run, which
includes scoring and pacing for the free-tier rate limit. `gpt-oss-120b` is a reasoning model, so
it is not instant.

Limits of this number: 60 questions on one schema is a small benchmark, and it measures
single-turn questions only. It is not a claim about other databases.

```powershell
$env:QUERYLENS_TEST_MODE="0"                                 # live model, key in .env
python -m eval.run_eval --delay 2.5                          # all 60, paced for free-tier limits
python -m eval.rescore eval/results/<report>.json            # re-score saved predictions
```

Fixture mode (`QUERYLENS_TEST_MODE=1`) answers 22 questions with pre-written plans to test the
pipeline without a model. Its 22/22 is **pipeline coverage, not model accuracy**.

## Engineering notes worth reading

Real bugs found while taking this live, each with a regression test:

- **The read-only role could not see foreign keys.** `information_schema.constraint_column_usage`
  only lists tables the current role owns, so the least-privilege reader saw no relationships and
  the model lost every join hint. Schema discovery now reads `pg_constraint`.
- **A lazy import raced under concurrent first requests.** `/readyz` and `/v1/schema` arriving
  together made one fail with `ImportError: cannot import name Row`. `psycopg` is now imported at
  module load.
- **Provider failures looked like 0% accuracy.** A retired model id made every call fail, and the
  report counted those as wrong answers. Provider errors are now reported separately and abort
  the run after three in a row.
- **Groq's free tier allows ~100 requests per day per model.** The planner now falls over to other
  free models on a rate limit, and the API returns `503 model_busy` with `Retry-After` when all are
  busy.

## Run it locally (Windows, no API key needed)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env
uvicorn querylens.api.main:app --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000/>. The default `.env` uses fixture mode and the bundled SQLite copy of
Chinook (`data/chinook.db`). For open questions, put a free [Groq](https://console.groq.com) key in
`.env` as `GROQ_API_KEY=` and set `QUERYLENS_TEST_MODE=0`. To use Neon, put the owner connection
string in `.env` as `NEON_ADMIN_URL=` and run `python -m scripts.setup_neon`: it loads the data,
creates the read-only role, writes the reader URL into `DATABASE_URL` and removes the owner URL.

## API

- `GET /healthz`: process health. `GET /readyz`: database answers `SELECT 1` (with latency).
- `GET /v1/schema`: tables, columns and relationships the assistant can query.
- `POST /v1/query` with `{"question": "..."}` returns `sql`, `columns`, `rows`, `assumptions`,
  `confidence` (model-reported, **not calibrated**), `self_corrections`, `model`, `prompt_version`,
  `request_id`, `duration_ms`. Errors: `422 clarification_required` (with `clarifying_questions`),
  `422 unsafe_or_invalid_sql`, `422 query_execution_failed`, `429 rate_limited` /
  `daily_budget_exhausted`, `503 model_busy` (with `Retry-After`). Raw database errors are logged,
  never returned.

## Tests and quality gate

```powershell
$env:QUERYLENS_TEST_MODE="1"; $env:DATABASE_URL=""; pytest -q; ruff check .
```

203 tests cover the SQL policy, read-only execution, the API (rate limits, CORS, proxy headers,
error codes), the planner (prompt leakage, fallback, correction), the scorer rules and the golden
set. 56 PostgreSQL integration tests run when `QUERYLENS_TEST_POSTGRES_URL` is set (they pass
against Neon) and are skipped otherwise. CI runs lint, tests, the fixture evaluation, the
frontend build and a Docker build with a smoke test.

## Known limits

- No authentication, tenancy, row/column-level authorization or PII masking: use non-sensitive data.
- Rate-limit state is per process; it resets on redeploy and is not shared across instances.
- Self-correction can still produce valid but wrong SQL; it is bounded and re-validated, not trusted.
- The free Render instance sleeps when idle, so the first request after a pause takes ~30–60 s.

## Repository map

```text
querylens/agent/     planner (versioned prompt, model fallback), fixtures, schema context
querylens/api/       FastAPI app, rate limiting
querylens/safety/    SQL AST policy
querylens/db.py      schema discovery and read-only execution
frontend/            static UI (Vercel); build.mjs injects the API URL
eval/                golden set (dev/holdout), scorer, runner, rescore, saved live reports
scripts/             SQLite build and Neon setup (data load + read-only role)
docs/                architecture, security, evaluation, deployment, ADRs, screenshots
render.yaml          Render blueprint for the API
```

## License

No license has been chosen yet. The bundled Chinook data is under its own license (see the header
of `data/chinook_postgres.sql`).
