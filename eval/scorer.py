"""Execution-based SQL evaluation helpers.

A prediction passes when its result set matches the gold result set:

- values are compared, not column aliases;
- numbers are normalised (ints/floats equal, rounded to 2 decimals) so
  ``SUM`` float noise or an extra ROUND does not decide the outcome;
- column order does not matter, and extra predicted columns are tolerated
  (e.g. returning an id next to a requested name). Missing columns fail;
- row order matters only when the gold query has a top-level ORDER BY.

This is a lightweight, documented evaluator, not a semantic-equivalence proof.
"""
from __future__ import annotations

import contextlib
from collections import Counter
from itertools import product
from typing import Any

import sqlglot

MAX_COLUMN_MAPPINGS = 5_000


def _norm(value: Any) -> Any:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        rounded = round(float(value), 2)
        return int(rounded) if rounded.is_integer() else rounded
    try:
        from decimal import Decimal
        if isinstance(value, Decimal):
            return _norm(float(value))
    except ImportError:  # pragma: no cover
        pass
    return value


def _rows(cursor_rows: list[Any]) -> list[tuple[Any, ...]]:
    out = []
    for row in cursor_rows:
        values = row.values() if isinstance(row, dict) else row
        out.append(tuple(_norm(value) for value in values))
    return out


def _sort_key(value: Any) -> tuple[int, str]:
    return (0, "") if value is None else (1, repr(value))


def has_top_level_order(gold_sql: str, dialect: str = "sqlite") -> bool:
    tree = sqlglot.parse_one(gold_sql, read=dialect)
    return tree.args.get("order") is not None


def compare_results(predicted: list[tuple], gold: list[tuple], ordered: bool) -> tuple[bool, str | None]:
    """Return (passed, failure_reason)."""
    if len(predicted) != len(gold):
        return False, "row_count_mismatch"
    if not gold:
        return True, None
    gold_width, pred_width = len(gold[0]), len(predicted[0])
    if pred_width < gold_width:
        return False, "missing_columns"

    pred_cols = [[row[k] for row in predicted] for k in range(pred_width)]
    gold_cols = [[row[j] for row in gold] for j in range(gold_width)]
    candidates: list[list[int]] = []
    for gcol in gold_cols:
        if ordered:
            options = [k for k, pcol in enumerate(pred_cols) if pcol == gcol]
        else:
            target = sorted(gcol, key=_sort_key)
            options = [k for k, pcol in enumerate(pred_cols) if sorted(pcol, key=_sort_key) == target]
        if not options:
            if not ordered:
                return False, "result_mismatch"
            # Values may exist but in a different order: distinguish for analysis.
            target = sorted(gcol, key=_sort_key)
            if any(sorted(pcol, key=_sort_key) == target for pcol in pred_cols):
                return False, "order_mismatch"
            return False, "result_mismatch"
        candidates.append(options)

    gold_counter = Counter(gold)
    for count, mapping in enumerate(product(*candidates)):
        if count >= MAX_COLUMN_MAPPINGS:
            break
        if len(set(mapping)) != len(mapping):
            continue
        projected = [tuple(row[k] for k in mapping) for row in predicted]
        if ordered:
            if projected == gold:
                return True, None
        elif Counter(projected) == gold_counter:
            return True, None
    return False, "result_mismatch"


def score(predicted_sql: str, gold_sql: str, db_connection: Any, dialect: str = "sqlite") -> tuple[bool, str | None]:
    try:
        predicted = _rows(db_connection.execute(predicted_sql).fetchall())
    except Exception:
        _rollback(db_connection)
        return False, "predicted_sql_error"
    try:
        gold = _rows(db_connection.execute(gold_sql).fetchall())
    except Exception:
        _rollback(db_connection)
        return False, "gold_sql_error"
    return compare_results(predicted, gold, ordered=has_top_level_order(gold_sql, dialect))


def execution_match(predicted_sql: str, gold_sql: str, db_connection: Any) -> bool:
    """Backward-compatible boolean wrapper around :func:`score`."""
    return score(predicted_sql, gold_sql, db_connection)[0]


def _rollback(conn: Any) -> None:
    # Best effort: SQLite connections without an open transaction may refuse.
    with contextlib.suppress(Exception):
        conn.rollback()
