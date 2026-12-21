# ADR 0011: Score row order only when the question asks for it, and allow ties

Status: accepted (2026-12-21)

## Context

The first live run (`openai/gpt-oss-120b`, `planner-v2`, golden set v2) scored dev 13/30 and
holdout 20/30. Reading every failure showed that most were scorer artefacts, not wrong answers:

- 14 `order_mismatch`: the gold SQL had an `ORDER BY` (often only for readability, e.g.
  `ORDER BY last_name`) and the question did not ask for an order; or the question did ask
  ("most common countries first") and the model ordered correctly, but rows that tie on the
  count came back in a different order. SQL does not define the order of ties.
- 2 `missing_columns`: "the customer full name" answered as one concatenated column, while the
  gold had `first_name` and `last_name`.
- 4 `result_mismatch` on dates: `strftime('%Y', ...)` returns the text `'2021'`, the model's
  `EXTRACT(YEAR ...)` returns the number `2021`.

## Decision

Golden set v3 and the scorer change as follows. The rules are written from the question
wording and SQL semantics and are applied to every item, dev and holdout alike:

1. `order_matters` is set only for questions that ask for an order ("sorted", "alphabetically",
   "... first", "in calendar order"). Other items compare result multisets.
2. When order matters, rows that tie on the gold query's first `ORDER BY` key may appear in any
   order (the key is added to the gold query as an extra column to find the ties).
3. Numeric strings compare equal to numbers (`'2021'` = `2021`, `'05'` = `5`).
4. An item may list `alternative_gold_sql` for an equally valid reading (one name column or two).

## Consequences

- Re-scoring the same first-run predictions with v3 gives dev 26/30 and holdout 27/30. Both
  numbers are reported, so the change is visible.
- The scorer is more lenient by design; regression tests pin each rule, including that a wrong
  order still fails and a wrong value still fails.
- The remaining failures are real: wrong interpretation (`ILIKE` vs `LIKE`, `DISTINCT`
  track names, month as a date), missing requested columns, and answering ambiguous
  questions instead of asking.
