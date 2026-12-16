# ADR 0008: Evaluate on the full dataset with a held-out split and a leak-free prompt

- Status: Accepted
- Date: 2026-12-16

## Context

Three problems made earlier evaluation results meaningless as model evidence:

1. The live planner prompt contained golden-set questions together with their exact
   gold SQL as few-shot examples, so a live score would partly measure recall of the prompt.
2. The demo database had two rows per table. Many wrong queries returned the same
   (often empty) result as the gold query and were scored as passes.
3. The prompt hard-coded Chinook-specific join hints, contradicting dynamic schema discovery.

## Decision

- Bundle the full Chinook dataset as `data/chinook.db`, built reproducibly from the
  upstream PostgreSQL script by `scripts/build_chinook_sqlite.py`. It is the default database.
- Few-shot examples use an unrelated retail schema. A test asserts that no golden
  question or gold SQL appears in the prompt. The prompt is versioned (`PROMPT_VERSION`).
- The golden set (v2, 60 items) has a `dev` split, which may be inspected while tuning,
  and a `holdout` split, which must not be. Reports break results down by split.
- A test asserts every gold query returns rows on the bundled database.
- The scorer tolerates extra predicted columns and float noise, and reports failure
  reasons (`row_count_mismatch`, `missing_columns`, `order_mismatch`, ...).
- Live runs record first-pass and with-correction results separately.
- Fixture mode reports uncovered questions as `skipped`; holdout questions never have fixtures.

## Consequences

- A published live score is a defensible number, with known limits: 60 hand-written
  questions on one schema, scored by execution results.
- Tuning the prompt against holdout failures would invalidate the holdout; add new
  holdout items instead and bump `GOLDEN_SET_VERSION`.
- The repository carries a ~1 MB binary database; it is reproducible from source.
