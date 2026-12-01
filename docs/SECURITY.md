# Security Notes

## Implemented controls

- Request question length validation.
- Single-statement SQL parsing.
- SELECT-only outer statement requirement.
- Rejection of DML/DDL nodes, `SELECT INTO`, row-locking SELECTs and a small denylist of known risky functions.
- Maximum row limit enforced in the parsed SQL tree.
- Canonical SQL returned by validation is the SQL passed to execution.
- Validation is repeated inside the database execution function.
- SQLite query-only mode and execution progress deadline.
- PostgreSQL read-only transaction and statement timeout.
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

SQLGlot parsing and a function denylist cannot prove that every SELECT is harmless. Database-specific functions, extensions, views, permissions, resource exhaustion and semantic data leakage remain concerns. The app is a learning/portfolio project and must not be pointed at production or sensitive databases.
