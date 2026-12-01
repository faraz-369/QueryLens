# Evaluation Methodology

## Current benchmark

The current golden set is a small, hand-authored set of 22 questions over the demo Chinook-style schema. It contains simple lookups, aggregations, joins, nested queries and two intentionally ambiguous questions.

## Modes

- `deterministic_fixture_coverage`: `SQLSENSE_TEST_MODE=1`. The planner returns exact pre-authored plans for exact fixture questions. This mode checks deterministic plumbing and is **not LLM accuracy**.
- `live_model`: `SQLSENSE_TEST_MODE=0` with a configured provider key. This runs the actual model planner. Results depend on provider/model availability and configuration.

## Scoring

The scorer executes predicted and reference SQL against the same database and compares result values. It ignores output aliases. It compares row order when the reference contains `ORDER BY`; otherwise it compares row multisets. This is a pragmatic benchmark, not a formal semantic-equivalence proof. It does not yet score latency, cost, schema grounding, refusal precision/recall, or safety violation rate as independent metrics.

## Reproducibility requirements for future runs

Every published model evaluation should record:

- UTC timestamp.
- Model/provider identifier.
- Prompt version or hash.
- Dataset version/hash.
- Database fixture version.
- Environment/configuration.
- Per-case SQL, execution outcome and failure category.
- Aggregate results and category-level breakdown.

Do not publish an accuracy number without stating the evaluation mode and dataset size. Do not compare fixture coverage with live model accuracy.
