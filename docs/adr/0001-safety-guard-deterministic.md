# ADR-0001: Deterministic safety guard for SQL execution

- Status: Accepted
- Date: 2026-07-14

## Context

QueryPilot must translate natural language into SQL without allowing destructive or non-deterministic behavior. The initial prototype was vulnerable to the common failure mode where a planner generates a query that is syntactically valid but unsafe to execute. In a demo setting, that risk is amplified because the system is exposed to arbitrary user prompts and executes against a live database.

## Decision

We will enforce a deterministic SQL safety guard before execution. The guard rejects statements that contain mutating keywords, parses the SQL into a structured form, and requires the statement to be a read-only SELECT. When the generated SQL omits a LIMIT clause, the guard appends a row cap so the interface remains bounded and predictable.

This guard runs before every execution attempt and again after any self-correction pass. The planner may still propose an unsafe query, but the guard blocks it before the database sees it. The rule set is intentionally simple and explicit so that behavior is easy to explain during demos and interviews.

## Consequences

The system is safer by default and easier to reason about. The execution path is deterministic, which helps both debugging and the evaluator. The trade-off is that the guard is conservative: some queries that are technically safe but structurally complex may be rejected or rewritten more aggressively than a human would prefer. That is acceptable for the current stage because the top priority is trustworthy read-only execution.
