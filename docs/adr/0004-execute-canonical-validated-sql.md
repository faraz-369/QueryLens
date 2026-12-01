# ADR 0004: Execute canonical validated SQL

- Status: Accepted
- Date: 2026-12-01

## Context

The previous API called the validator but discarded its returned SQL. This meant the row-limit normalization performed by the guard was not guaranteed to reach the execution layer.

## Decision

`validate_sql` returns canonical SQL. The API executes that exact value, and the database boundary validates again before execution.

## Consequences

- The normalized row limit is actually applied.
- Validation is repeated at the execution boundary.
- Tests can assert the exact statement that is executed.
- There is a small amount of duplicate parsing cost, accepted in exchange for a stronger trust boundary.
