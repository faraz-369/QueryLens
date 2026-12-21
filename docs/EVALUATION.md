# Evaluation Methodology

## Current benchmark

`chinook-golden-v3`: 60 hand-written questions over the full bundled Chinook database
(`data/chinook.db`), in two splits (ADR 0008):

- `dev` (30): may be read while improving the prompt.
- `holdout` (30): must not be used for prompt tuning. Report it separately.

Categories: simple lookup, filter, aggregation, join, multi-join, self-join, nested, date,
ranking, window, set operation, ambiguous (expects a clarifying question) and unanswerable
(the schema lacks the data; expects a refusal/clarification). Every gold query is tested to
return rows, so an empty wrong answer cannot match an empty gold answer.

The live prompt shares no questions or SQL with this set; a test enforces it.

## Running

```powershell
python -m eval.run_eval                    # everything
python -m eval.run_eval --split holdout    # one split
python -m eval.run_eval --delay 2.5        # pause between calls to respect free-tier rate limits
```

## Modes

- `deterministic_fixture_coverage`: `QUERYLENS_TEST_MODE=1`. The planner returns exact pre-authored plans for exact fixture questions. This mode checks deterministic plumbing and is **not LLM accuracy**.
- `live_model`: `QUERYLENS_TEST_MODE=0` with a configured provider key. This runs the actual model planner. Results depend on provider/model availability and configuration.

## Scoring

The scorer executes predicted and reference SQL against the same database and compares
result values (ADR 0008):

- aliases and column order are ignored; extra predicted columns are tolerated; missing columns fail;
- numbers are normalised (int/float, 2 decimals);
- numeric strings equal numbers (`'2021'` = `2021`), so formatted years and months compare;
- row order is compared only for questions that ask for an order (`order_matters`), and rows
  that tie on the gold's first `ORDER BY` key may come in any order (ADR 0011);
- an item may list `alternative_gold_sql` for equally valid readings (one name column or two);
- failures are categorised (`row_count_mismatch`, `missing_columns`, `order_mismatch`,
  `result_mismatch`, `predicted_sql_error`, `rejected:*`, `answered_instead_of_clarifying`,
  `unnecessary_clarification`).

Reports include `first_pass` (planner only) and `with_correction` (after bounded
self-correction, which runs only on validation/execution errors, as in the API), per split
and per category, plus p50/p95 latency. Evaluation validates with a very high row cap so the
demo's 200-row cap never changes a result. This is a pragmatic benchmark, not a formal
semantic-equivalence proof, and 60 questions on one schema is a small sample.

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
