# Testing Strategy

## Automated coverage in this repository

- SQL policy: empty input, multiple statements, DML/DDL, SELECT INTO, locking SELECT, risky functions, row-limit insertion and clamping, CTEs, set operations, system catalogs, table allowlist and OFFSET caps.
- API: fixture flow, clarification, allowlist rejection, schema endpoint, rate limiting (429 + Retry-After, daily budget, sliding window) and proxy-header handling.
- Golden set: unique ids, no fixtures for holdout items, every gold query returns rows on the bundled database.
- Data build: the SQLite conversion reproduces the upstream Chinook row counts, literals and ISO dates.
- Database integration: dynamic SQLite schema discovery, foreign-key discovery, read-only enforcement and row caps.
- Planner: correction returns the validator's canonical SQL; fixture mode needs no API key (plan and correction); retries send the latest failed SQL; the prompt contains no golden questions or answers; loose model JSON is normalised.
- Evaluation scorer: alias- and column-order-independent comparison, extra-column tolerance, float normalisation, multiset vs ordered comparison and failure reasons.

## Run locally

```powershell
$env:QUERYLENS_TEST_MODE="1"
pytest -q
ruff check .
```

## Test quality principles

- A passing deterministic fixture is not an LLM accuracy result.
- Unit tests should not require a hosted model or live database server.
- Add regression tests for every discovered defect.
- Keep failure cases in the suite; do not silence errors with `|| true`.
- Integration tests should use temporary databases and clean up after themselves.
- A green test suite is evidence for covered behavior only, not proof of production readiness.
