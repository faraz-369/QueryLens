# ADR 0007: Record evaluation provenance

- Status: Accepted
- Date: 2026-12-01

## Context

A pass rate is not interpretable without knowing whether the planner used fixtures or a live model, which model and prompt were used, and which dataset was evaluated.

## Decision

Evaluation reports record mode, provider, model, prompt version, dataset version and SHA-256 dataset hash, database engine, per-case duration and failure category.

## Consequences

- Runs are easier to compare and audit.
- The report does not yet capture provider-side model revision identifiers or token cost; those require additional provider instrumentation.
