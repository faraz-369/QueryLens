# QueryPilot Architecture

## Request lifecycle

1. FastAPI validates that the question is non-empty and no longer than 2,000 characters.
2. The application discovers current database metadata for this request. Importing the API module does not require a database connection.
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

- `sqlsense/api/main.py`: HTTP contract, request lifecycle, correction orchestration and structured logging.
- `sqlsense/agent/planner.py`: model planning, deterministic test fixtures and bounded correction attempts.
- `sqlsense/agent/schema.py`: formats live metadata into model context.
- `sqlsense/safety/sql_guard.py`: SQL AST policy and canonical SQL generation.
- `sqlsense/db.py`: metadata discovery and read-only database execution.
- `eval/`: golden prompts and execution-result comparison.

## Known architectural limits

The current API is synchronous. Schema metadata is fetched on each request rather than cached. There is no authentication, tenant model, policy engine for per-table/per-column authorization, query-cost estimator, distributed tracing or calibrated confidence model. These are explicit future design areas, not implemented features.
