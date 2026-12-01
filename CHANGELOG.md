# Changelog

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
