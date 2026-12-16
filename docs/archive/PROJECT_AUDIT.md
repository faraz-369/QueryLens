# Project Audit

## Scope and method

This audit covers the repository in its current state and was created during Phase 0. It is based on source inspection, the existing test suite, the deterministic evaluation harness, lint output, and a running local instance.

## Executive assessment

QueryPilot is a small, functioning FastAPI proof of concept for read-only natural-language-to-SQL access. It already contains useful safety, schema-discovery, fixture, and evaluation foundations. It is not yet a defensible business data intelligence product: it has no user or database-selection authorization model, the live planner has limited reliability evidence, and several product and operational surfaces are unfinished or undocumented.

## Existing architecture

```mermaid
flowchart TD
    U[Browser or API client] --> API[FastAPI request validation]
    API --> DBMETA[SQLite PRAGMA or PostgreSQL information_schema]
    DBMETA --> PLAN[Groq JSON planner or exact deterministic fixtures]
    PLAN --> GUARD[SQLGlot SELECT-only policy]
    GUARD -->|canonical SQL| EXEC[Restricted database execution]
    GUARD -->|unsafe SQL| RETRY[At most 2 correction attempts]
    RETRY --> GUARD
    EXEC -->|error| RETRY
    RETRY --> EXEC
    EXEC --> RESPONSE[SQL, rows, assumptions, diagnostics]
```

### Main components

- `sqlsense/api/main.py`: FastAPI routes, request validation, orchestration, self-correction, response shape, and stable error codes.
- `sqlsense/agent/planner.py`: Groq chat planning, deterministic fallback fixtures, JSON parsing, and bounded correction.
- `sqlsense/agent/schema.py`: Formats discovered columns and foreign keys into model context.
- `sqlsense/db.py`: SQLite/PostgreSQL connection handling, live schema discovery, read-only execution, and row/resource limits.
- `sqlsense/safety/sql_guard.py`: SQLGlot parsing and deterministic SQL policy.
- `sqlsense/static/index.html`: Plain HTML, CSS, and JavaScript browser interface.
- `eval/`: Golden questions, execution-result scoring, and report generation.
- `tests/`: Unit and temporary-SQLite integration coverage.
- `docs/adr/`: Accepted architecture decisions for the safety guard, provider choice, evaluation, and schema discovery.

### Technology stack

- Python 3.11+ project metadata
- FastAPI/Pydantic
- Uvicorn
- SQLGlot
- Groq Python SDK
- SQLite and optional PostgreSQL through psycopg
- pytest and Ruff
- GitHub Actions
- Vanilla HTML/CSS/JavaScript

No application database or separate frontend framework is present.

## Current functionality

### Verified functionality

- `GET /healthz` returns process-level application health. It does not test the database or provider.
- `GET /` serves the browser interface.
- `POST /v1/query` validates the question length, discovers the schema, plans SQL, validates it, executes it, and returns structured diagnostics.
- SQLite is initialized with a small demo data set when no tables exist.
- PostgreSQL schema discovery is implemented through `information_schema`.
- Exactly one statement is required and the outer statement must be a `SELECT`.
- SQL is canonicalized and revalidated at the database boundary.
- SQLite execution enables `PRAGMA query_only` and a progress-handler deadline.
- PostgreSQL execution attempts a read-only transaction and statement timeout.
- Existing or missing `LIMIT` values are constrained to a maximum of 200.
- The browser renders user and database values with text nodes rather than HTML interpolation.
- Deterministic fixture mode is separate from live Groq mode.
- The evaluation report records mode, provider/model metadata, dataset hash, database engine, category counts, and per-case duration.
- The local server started successfully on port 8000 and a fixture query returned 2 tracks.

### Verified baseline checks

- Test suite: 25 tests passed.
- Deterministic evaluation: 22/22 fixture cases passed.
- Live model accuracy: not tested; no live provider key was used.
- Ruff: 11 findings remain. These include import/style findings, broad exception handling, and a deprecation-style `datetime.timezone` recommendation.
- Test environment warning: Starlette reports that `TestClient` is deprecated in the installed dependency set and suggests `httpx2`.

## Current user workflow

1. The user enters a question or chooses a sample chip in the browser.
2. The API fetches live database schema metadata.
3. In fixture mode, exact known questions are mapped to authored SQL. Unknown fixture questions fail closed.
4. In live mode, a Groq model receives a system prompt and JSON response instructions.
5. The API validates the candidate and may request a correction after validation or execution failure.
6. The database executes canonical SQL only.
7. The UI displays SQL, safety badges, execution mode, a result table, and safe error panels.

The current demo database is the music-store-style Chinook dataset, not a sales/orders/payments/inventory business scenario.

## Verified strengths

- `validate_sql` is called before execution and again in `run_readonly_query`.
- The execution path cannot execute the uncanonicalized model string.
- SQL policy is structurally explicit and easier to explain than prompt-only restrictions.
- Live metadata discovery replaces a fixed table/relationship list.
- Fixture mode avoids provider dependence for local smoke tests and CI.
- Results and SQL are represented in a structured JSON contract.
- Request IDs and basic duration/error logging provide a small observability foundation.
- Browser result/error rendering avoids direct HTML interpolation.
- Tests cover the core guard, fixtures, temporary-SQLite execution, API responses, and result scoring.
- Evaluation metadata distinguishes fixture coverage from live-model accuracy.

## Weaknesses and risks

### Product and workflow

- No database connection or database-selection workflow exists. The application reads one `DATABASE_URL`.
- No business-answer explanation is generated; the UI exposes assumptions and SQL but does not explain a result in natural language.
- The UI does not clearly surface the request ID or result assumptions.
- No answer confidence explanation or calibration exists.
- Empty results are accepted and returned without a clear “no matching records” explanation.
- The browser and API have no authentication or authorization.
- The music-store demo does not support the proposed sales, customers, overdue payments, regions, delayed orders, or monthly revenue business examples.
- The name/branding change requested by the product direction has not been made and should not be made until the consequence is approved.

### Database safety

- Database credentials and table access still rely on external database permissions.
- No application-level allowed-schema, allowed-table, or allowed-column policy exists.
- PostgreSQL metadata discovery is not schema-filtered.
- SQLite can discover every non-internal table in the selected file.
- Views and database-specific functions remain an unbounded trust concern.
- The denylist is a small explicit set, not a complete SQL-risk policy.
- SQLGlot parsing is dialect-aware but cannot guarantee semantic harmlessness or protect against resource exhaustion alone.
- SQLite and PostgreSQL timeout controls exist, but no explicit query-cost, memory, connection, or concurrent-request resource policy exists.
- PostgreSQL read-only behavior requires `SET TRANSACTION READ ONLY` to execute correctly; application safety does not replace role grants.
- The `DATABASE_URL` is loaded at module import and held in a module-level variable. Tests monkeypatch it, but other environment changes require process restart.

### SQL generation reliability

- Live model output is parsed but not strongly typed. No Pydantic model is used for model responses.
- No validation verifies that model-selected table or column names exist before SQLGuard/execution.
- Schema discovery provides no table/column allowlist to the validator.
- A model response containing valid JSON with incorrect types or unexpected fields is only partially normalized.
- Unknown fixture questions fail through planning rather than through a dedicated unsupported-question response.
- Correction is limited to 2 attempts, but test-mode correction behavior needs more explicit coverage.
- The exact database error can be included in provider correction prompts, and provider prompt/error handling has no data minimization review.
- Live model latency, provider failures, malformed responses, rate limits, and JSON failures are not measured in a live evaluation.
- There is no local/open-source model fallback in the implemented code.

### Explainability and observations

- `assumptions` come directly from the planner and are not independently verified.
- `confidence` is model-provided and the documentation already notes it is not calibrated.
- The UI does not show assumptions, request ID, duration, or correction details.
- API logs request IDs and basic duration/row/correction counts, but do not record validation outcome categories or provider token usage.
- Provider exceptions are logged server-side, but no structured provider-failure metric exists.
- Browser data is not persisted or exported.

### Evaluation and test gaps

- The golden set covers 22 exact Chinook-style cases only.
- It lacks real date-based questions, unsafe-SQL cases, invalid questions, unsupported requests, incorrect-schema assumptions, database failure simulations, empty-result cases, and live-provider cases.
- The scorer only measures executed result values and alias-insensitive values. It does not formally prove business-answer correctness.
- Fixture coverage measures exact mapping behavior, not model generalization.
- No live baseline exists for SQL validity, result correctness, ambiguity precision/recall, unsafe-query rejection, latency, or provider cost.
- No test currently verifies the API's provider/schema/database failure branches comprehensively.
- No test verifies table/column grounding or end-to-end correction under live-model-style failures.
- No test verifies query timeout behavior, concurrent load, large-row behavior, or PostgreSQL execution.
- Ruff currently reports broad catches and lint debt rather than a clean quality gate.

### Technical debt

- Deterministic fallback data is duplicated between `FALLBACK_PLANS`, the golden set, and UI sample questions.
- The correction prompt and planning prompt duplicate provider setup and dialect logic.
- The `GROQ_API_KEY` is checked in several separate places.
- Correction code uses broad exception catches and stores network/runtime text in local variables.
- The evaluation runner catches broad exceptions and records the exception type as a failure category.
- The UI title and descriptions still say “NL-to-SQL Agent,” not the requested business-intelligence positioning.
- The supplied Chinook SQL file is only a copy comment, while the demo database is generated in `sqlsense/db.py`; the import workflow is incomplete or inconsistent.
- The project README reports no license.
- There is no dedicated `AGENTS.md` detail beyond engineering instructions.
- The repository root is not a Git repository in the current environment.

## Missing tests

Priority test gaps, all currently unverified:

1. Malformed or non-JSON provider responses.
2. Provider missing, invalid, unreachable, or rate-limited.
3. Empty schema and missing-table/column scenarios.
4. Unsafe SQL variants beyond the current denylist.
5. Multi-statement and comment-obfuscated statement handling.
6. Invalid question and unsupported operation behavior.
7. Ambiguity precision and clarification quality.
8. Empty result and timeout/permission error behavior.
9. Correction success and correction budget exhaustion.
10. PostgreSQL read-only execution and schema discovery.
11. Table/column allowlist enforcement.
12. Concurrent requests and large/slow query behavior.

## Reliability risks

1. **Semantic incorrectness:** syntactically valid SQL can answer the wrong business question.
2. **Schema grounding:** the model can use absent or incorrect names despite schema context.
3. **Provider dependency:** live planning can fail on credentials, network, rate limits, or malformed output.
4. **Prompt brittleness:** prompt-only examples and JSON instructions do not constrain behavior.
5. **Resource exhaustion:** SELECT-only checks do not prevent expensive joins, scans, or database-specific functions.
6. **Over-broad data access:** database account permissions are the only table/column boundary.
7. **Non-repeatable live evaluation:** provider behavior may vary over time and is not baselined here.
8. **UI overstatement:** confidence and mode indicators can be mistaken for calibrated correctness or production readiness.

## Security concerns

### Implemented

- Read-only SQLite and PostgreSQL execution mechanisms
- SELECT-only outer statement enforcement
- SQL canonicalization and second validation
- Basic row limit and timeout controls
- Text-only browser rendering
- `.env` and database/cache exclusions

### Not implemented

- Authentication and authorization
- Per-user/table/column access policy
- Sensitive-field masking or PII policy
- Schema/table allowlists
- Centralized secret management
- TLS/network policy enforcement
- Formal threat model
- Distributed tracing
- Rate limiting and abuse prevention
- Audit trail of approved or rejected business questions

The project documentation correctly warns that SQLGlot policy is not a security guarantee.

## Technical priorities

The recommended Phase 1-2 sequence is:

1. Present a product scope and approval gate before later implementation.
2. Define the MVP dataset and allowed tables/columns.
3. Establish typed model outputs and schema-grounded candidate validation.
4. Add application-level database policy and connection configuration.
5. Separate provider failures, invalid SQL, ambiguous questions, database failures, and unsupported operations.
6. Expand unsafe and failure-oriented tests.
7. Replace the exact-fixture benchmark coverage with categories covering real business questions and deterministic synthetic data.
8. Improve UI explanations without presenting assumptions or confidence as verified facts.
9. Add live-provider baseline evidence only with an explicitly configured provider.
10. Address lint debt and CI quality gates after functionality is stable.

## Phase 0 conclusion

Phase 0 is complete. The repository has a credible read-only SQL safety core and a repeatable local fixture/evaluation baseline, but it is not yet a defensible business intelligence product. No application code should be changed or later-phase implementation started until the Product Definition phase and a major-change approval gate are completed.
