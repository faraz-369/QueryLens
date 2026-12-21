# QueryLens Architecture

## Deployment shape

Vercel serves the static UI (`frontend/`), Render runs the FastAPI container, and Neon
PostgreSQL holds the data behind a read-only role (ADR 0010, `docs/DEPLOYMENT.md`). Locally,
the API serves the UI itself and uses the bundled SQLite database.

## Request lifecycle

1. FastAPI validates that the question is between 3 and 2,000 characters, and the rate limiter checks the caller's per-minute window and the global daily budget.
2. The application reads database metadata (cached for `QUERYLENS_SCHEMA_CACHE_SECONDS`); the discovered table names become the validator's allowlist. Importing the API module does not require a database connection.
3. The planner returns either a clarification request or a candidate SQL statement.
4. `validate_sql` parses exactly one statement, enforces the read-only SELECT policy, rejects selected risky constructs, clamps the row limit and returns canonical SQL.
5. The API executes that canonical SQL. The database module validates again at the execution boundary.
6. On a failure, the planner may propose a correction up to the configured attempt budget. Every correction is passed through the same validator before execution.
7. The response includes a request ID, duration, execution mode and result data.

## Trust boundaries

- User natural-language input is untrusted.
- LLM output is untrusted and is never executed directly.
- SQL validation is a deterministic policy layer, but not a substitute for database permissions.
- Database result values are untrusted display data; the UI uses text nodes for error messages and table cells.
- Provider and database exceptions are logged server-side; clients receive stable error codes and request IDs.

## Important modules

- `querylens/api/main.py`: HTTP contract, request lifecycle, correction orchestration and structured logging.
- `querylens/agent/planner.py`: versioned prompts, model planning and bounded correction attempts.
- `querylens/agent/fixtures.py`: exact-match deterministic plans for test mode.
- `querylens/api/rate_limit.py`: per-client and daily request limits.
- `scripts/build_chinook_sqlite.py`: reproducible build of the bundled database.
- `querylens/agent/schema.py`: formats live metadata into model context.
- `querylens/safety/sql_guard.py`: SQL AST policy and canonical SQL generation.
- `querylens/db.py`: metadata discovery and read-only database execution.
- `eval/`: golden questions (dev/holdout), execution-result scoring and the report runner.

## Known architectural limits

The current API is synchronous. Rate-limit state is per process. There is no authentication, tenant model, policy engine for per-table/per-column authorization, query-cost estimator, distributed tracing or calibrated confidence model. These are explicit future design areas, not implemented features.
