# Security Notes

## Implemented controls

- Request question length validation.
- Single-statement SQL parsing.
- Outer statement must be a SELECT or a UNION/INTERSECT/EXCEPT of SELECTs.
- Rejection of DML/DDL nodes, `SELECT INTO`, row-locking SELECTs and a denylist of risky functions (settings, sleeps, file access, large blobs, sequences, locks, extension loading).
- System catalogs (`pg_catalog`, `information_schema`, `sqlite_*`, `pg_*`) are always rejected.
- Table allowlist: only tables discovered from the configured database's metadata may be referenced (ADR 0009).
- `OFFSET` capped at 10,000.
- Maximum row limit enforced in the parsed SQL tree.
- Canonical SQL returned by validation is the SQL passed to execution.
- Validation is repeated inside the database execution function.
- SQLite queries open the file in `mode=ro`, enable `PRAGMA query_only` and use a progress-handler deadline.
- PostgreSQL read-only transaction and statement timeout.
- CORS allows only origins listed in `QUERYLENS_CORS_ORIGINS` (GET/POST, `Content-Type` only).
- On Neon the app connects as `querypilot_reader`: SELECT-only grants, `default_transaction_read_only = on`, 5 s role-level `statement_timeout`; the setup script verifies writes are refused (ADR 0010).
- CSV export prefixes cells starting with `= + - @` so database values cannot run as spreadsheet formulas.
- Per-client rate limiting and a global daily query budget on `/v1/query`; proxy headers are trusted only when configured.
- Browser error messages and result cells are rendered as text rather than interpolated HTML.
- `.env`, local databases and generated environments are excluded from source control.

## Required deployment controls

These controls are not replaced by the application guard:

1. Use a dedicated DB role with only the minimum required `SELECT` permissions.
2. Grant access only to approved schemas and tables.
3. Do not use a database owner, superuser or account with write permissions.
4. Use TLS for remote database connections.
5. Keep credentials in a secret manager or protected environment variables.
6. Add authentication and authorization before exposing the API beyond localhost.
7. Add per-user/table/column policies and sensitive-field masking before connecting sensitive datasets.
8. Set network egress and database resource limits.
9. Review allowed SQL functions for the target database and workload.

## Threats not fully addressed

Cross-join row explosions are bounded only by the timeout and row cap. Rate-limit state is per process. SQLGlot parsing and a function denylist cannot prove that every SELECT is harmless. Database-specific functions, extensions, views, permissions, resource exhaustion and semantic data leakage remain concerns. The app is a learning/portfolio project and must not be pointed at production or sensitive databases.
