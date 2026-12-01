# Testing Strategy

## Automated coverage in this repository

- SQL policy: empty input, multiple statements, DML/DDL, SELECT INTO, locking SELECT, risky functions, row-limit insertion and clamping, and CTE SELECT handling.
- Database integration: dynamic SQLite schema discovery, foreign-key discovery, read-only enforcement and row caps.
- Planner: correction returns the validator's canonical SQL; deterministic fixture mode does not require an API key.
- Evaluation scorer: alias-independent value comparison, multiset comparison for unordered results and order-sensitive comparison when the reference uses ORDER BY.

## Run locally

```powershell
$env:SQLSENSE_TEST_MODE="1"
$env:DATABASE_URL="sqlite:///./.tmp_sqlsense.db"
pytest -q
```

## Test quality principles

- A passing deterministic fixture is not an LLM accuracy result.
- Unit tests should not require a hosted model or live database server.
- Add regression tests for every discovered defect.
- Keep failure cases in the suite; do not silence errors with `|| true`.
- Integration tests should use temporary databases and clean up after themselves.
- A green test suite is evidence for covered behavior only, not proof of production readiness.
