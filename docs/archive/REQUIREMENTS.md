# Product Requirements

## Problem

A user wants to ask questions about relational data without writing SQL. The system should help translate a question into a query while keeping execution bounded and read-only.

## Core user workflow

1. User enters a natural-language question.
2. System inspects the available schema.
3. System generates a candidate query or requests clarification.
4. System validates the query against a deterministic policy.
5. System executes the canonical query within resource limits.
6. System returns SQL and results or a safe, actionable error.

## Functional requirements

- Support SQLite and PostgreSQL metadata discovery and read-only execution.
- Reject non-SELECT and multi-statement SQL.
- Enforce a configurable maximum row count.
- Bound execution time.
- Support bounded self-correction with revalidation.
- Return structured API responses and request IDs.
- Provide deterministic local fixture mode.
- Provide an execution-based evaluation runner.

## Non-functional requirements

- Never execute raw, unvalidated model output.
- Keep provider credentials outside source control.
- Fail closed when validation fails.
- Keep API error responses free of raw database exception details.
- Make test mode visibly distinct from live model mode.
- Keep the project runnable on a standard laptop without a GPU.

## Non-goals for this iteration

- Production multi-tenancy.
- Authentication and authorization.
- Enterprise data governance.
- Guaranteed semantic correctness.
- Model training or fine-tuning.
- Multi-agent orchestration.
- Claims of production readiness or benchmark-leading accuracy.
