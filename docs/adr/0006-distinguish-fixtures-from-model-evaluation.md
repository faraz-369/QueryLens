# ADR 0006: Distinguish deterministic fixtures from model evaluation

- Status: Accepted
- Date: 2026-12-01

## Context

Test mode uses exact question-to-SQL fixtures. Reporting this mode as model accuracy is misleading because the model is not generating those answers.

## Decision

Evaluation reports label the mode as `deterministic_fixture_coverage` or `live_model`. Fixture mode includes an explicit warning.

## Consequences

- Local no-key checks remain reproducible.
- Public benchmark claims must come from actual live-model runs.
- Historical result files are retained as historical artifacts, not presented as current verified scores.
