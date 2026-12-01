# ADR-0003: Eval-first development

- Status: Accepted
- Date: 2026-07-14

## Context

A natural-language-to-SQL system can look impressive in a demo while still being fragile in real use. The project needed a disciplined way to measure progress rather than relying on anecdotal examples. That made an eval-driven workflow necessary from the beginning.

## Decision

We will treat the golden-set evaluator as the primary development loop. Each change to the planner, safety guard, or execution path should be validated against the same question set and scored by execution equivalence. The evaluator should also capture per-category breakdowns so regressions are visible in a targeted way.

This decision led to the current workflow of running the evaluator, reading the results, and using the output to guide the next change. The repository now includes the golden set, scorer, and result artifacts so the project can be judged by measured behavior rather than by demo polish alone.

## Consequences

The project is now more disciplined and easier to improve incrementally. A clear score and category breakdown make it possible to communicate progress honestly to employers and collaborators. The trade-off is that the eval set is still small and should not be mistaken for a large-scale benchmark. It is a useful baseline, but the system remains a work in progress rather than a mature production-grade product.
