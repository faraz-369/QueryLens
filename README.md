# QueryPilot

**A safety-first natural-language-to-SQL assistant with schema discovery, bounded self-correction and an evaluation harness.**

QueryPilot accepts a natural-language question, discovers the configured database schema, asks an LLM to propose SQL, validates the generated statement with SQLGlot, and executes only a bounded read-only query.

> **Project status:** portfolio / engineering-learning project. It is not certified for production use or multi-tenant enterprise data. Use a dedicated database account with read-only privileges and test against non-sensitive data.

## What it does

1. Discovers tables, columns and foreign-key relationships from SQLite or PostgreSQL metadata.
2. Builds schema context for the planner.
3. Uses Groq (Llama 3.3 70B by default) to generate a query, or deterministic fixtures when `SQLSENSE_TEST_MODE=1`.
4. Parses the candidate SQL and permits exactly one read-only `SELECT` statement.
5. Rejects DML, DDL, locking queries and selected high-risk functions.
6. Applies or clamps a maximum row limit.
7. Executes the canonical validated SQL in a read-only database context with a timeout.
8. Attempts a bounded model correction after validation or execution failure.
9. Returns the SQL, result rows, assumptions, correction count, execution mode and request diagnostics.

## Architecture

```mermaid
flowchart TD
    U[Browser / API client] --> API[FastAPI request validation]
    API --> META[Live schema introspection]
    META --> PLAN[LLM planner / deterministic fixture]
    PLAN --> GUARD[SQLGlot AST safety policy]
    GUARD -->|validated canonical SQL| DB[Read-only DB execution]
    GUARD -->|invalid| FIX[Bounded self-correction]
    FIX --> GUARD
    DB -->|execution error| FIX
    DB --> RESULT[Structured response]
    RESULT --> U
```

The safety guard is deterministic policy enforcement, not a guarantee that an LLM query is semantically correct. Database permissions remain the final security boundary.

## Requirements

- Python 3.11 or newer.
- Windows, macOS or Linux.
- Internet access only if using the hosted Groq model or installing packages.
- SQLite works locally without a database server.
- PostgreSQL is optional.

## Windows setup (VS Code)

**Simplest option:** extract the ZIP, open the folder in VS Code, then double-click `setup_windows.bat`. After setup completes, double-click `run_sqlsense.bat`. Keep the terminal window open while using the app.

Manual setup (if you prefer to see each command):

1. Extract the ZIP.
2. In VS Code, choose **File → Open Folder** and select the extracted `sqlsense` folder.
3. Open **Terminal → New Terminal**.
4. Create a virtual environment:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

5. Install the project:

   ```powershell
   python -m pip install --upgrade pip
   pip install -e ".[dev]"
   ```

6. Copy the example environment file:

   ```powershell
   Copy-Item .env.example .env
   ```

7. For a no-key local smoke test, keep `SQLSENSE_TEST_MODE=1` in `.env` and start the API:

   ```powershell
   uvicorn sqlsense.api.main:app --host 127.0.0.1 --port 8000
   ```

8. Open <http://127.0.0.1:8000/>.

The first SQLite run creates `.tmp_sqlsense.db` with a tiny demo dataset. The deterministic mode recognizes only the exact fixture questions in `sqlsense/agent/planner.py`; it is intended for reproducible local checks, **not as a demonstration of LLM accuracy**.

### Enable live LLM planning

1. Obtain a Groq API key.
2. Put it in `.env` as `GROQ_API_KEY=...`.
3. Set `SQLSENSE_TEST_MODE=0`.
4. Restart Uvicorn.

Never commit `.env` or paste real keys into issues, screenshots or public AI chats. Rotate a key if it has been exposed.

## API

### `GET /healthz`

Returns a process-level health response. It does not prove that the configured database or LLM provider is reachable.

### `POST /v1/query`

Request:

```json
{"question": "List the names of all artists alphabetically."}
```

Successful response fields include:

- `sql`: canonical validated SQL that was executed.
- `columns` and `rows`: returned result data.
- `assumptions`: planner assumptions.
- `confidence`: model-provided estimate; not calibrated probability.
- `self_corrections`: number of correction attempts accepted.
- `safety_passed`: validation succeeded.
- `execution_mode`: `deterministic_fallback` or `llm`.
- `request_id` and `duration_ms`: basic diagnostics.

Ambiguous questions return HTTP 422 with `clarifying_questions`. Other rejected or failed queries return a structured error code and request ID. Raw database exception details are not returned to the browser.

## Tests and evaluation

Run tests:

```powershell
$env:SQLSENSE_TEST_MODE="1"
$env:DATABASE_URL="sqlite:///./.tmp_sqlsense.db"
pytest -q
```

Run the evaluation harness:

```powershell
python -m eval.run_eval
```

The evaluation report is written to `eval/results/`. When test mode is enabled, the report is labelled `deterministic_fixture_coverage`. This measures fixture-path behavior, **not model generalization or production accuracy**. For a meaningful LLM evaluation, disable test mode, configure a provider key, run the same fixed dataset, and preserve the model/prompt/dataset versions with the report.

The scorer compares executed result values and preserves row ordering when the reference query includes `ORDER BY`. It is still a lightweight benchmark and not a proof of semantic equivalence.

## Security model and limitations

- The application accepts only a single parsed `SELECT` statement.
- SQL is parsed and normalized before execution; the normalized return value is the one executed.
- Existing limits are clamped to the configured maximum.
- SQLite connections enable `PRAGMA query_only` for query execution and use a progress-handler deadline.
- PostgreSQL uses a read-only transaction and `statement_timeout`.
- Some known risky SQL functions are denied. This list is not exhaustive.
- **Use a dedicated PostgreSQL role with only `CONNECT`, schema `USAGE`, and `SELECT` privileges on approved tables. Do not use a superuser or database owner.**
- There is no user authentication, tenant isolation, row-level authorization policy, PII redaction, distributed tracing or formal threat-model sign-off.
- The confidence field is generated by the model and is not calibrated.
- Self-correction can still produce semantically incorrect SQL; correction is bounded and revalidated, not trusted.
- Never connect this demo to sensitive or production databases.

## Repository map

```text
sqlsense/
├── sqlsense/
│   ├── agent/       # LLM planning and live schema context
│   ├── api/         # FastAPI endpoints and request/response models
│   ├── safety/      # SQL AST policy and canonicalization
│   ├── static/      # Browser UI
│   └── db.py        # Database discovery and read-only execution
├── eval/            # Golden questions, result scorer and evaluation runner
├── tests/           # Unit and SQLite integration tests
├── docs/            # Architecture, security and engineering decisions
└── .github/         # CI quality gate
```

## Engineering decisions

See [Architecture Decision Records](docs/adr/README.md), [Architecture](docs/ARCHITECTURE.md), [Security](docs/SECURITY.md), [Testing](docs/TESTING.md) and [Evaluation](docs/EVALUATION.md).

## License

No license was present in the supplied project archive. Add an explicit license before inviting external reuse or contributions.
