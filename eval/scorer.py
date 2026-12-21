"""Execution-based SQL evaluation helpers.

A prediction passes when its result set matches the gold result set:

- values are compared, not column aliases;
- numbers are normalised (ints/floats equal, rounded to 2 decimals) so
  ``SUM`` float noise or an extra ROUND does not decide the outcome;
- column order does not matter, and extra predicted columns are tolerated
  (e.g. returning an id next to a requested name). Missing columns fail;
- numeric strings are compared as numbers, so ``'2021'`` (a formatted year)
  equals ``2021`` and ``'05'`` equals ``5``;
- row order matters only when the question asks for an order
  (``order_matters`` in the golden set). Rows that tie on the gold query's
  first ORDER BY key may appear in any order, because SQL does not define
  the order of ties;
- an item may list ``alternative_gold_sql`` for equally valid readings of the
  question (e.g. a full name as one column or as two). Any match passes.

This is a lightweight, documented evaluator, not a semantic-equivalence proof.
"""
from __future__ import annotations

import contextlib
import re
from collections import Counter
from itertools import product
from typing import Any

import sqlglot
from sqlglot import exp

MAX_COLUMN_MAPPINGS = 5_000


_NUMERIC_STRING = re.compile(r"[+-]?\d+(\.\d+)?")


def _norm(value: Any) -> Any:
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and _NUMERIC_STRING.fullmatch(value.strip()):
        return _norm(float(value))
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


ORDER_KEY_ALIAS = "__querylens_order_key"


def with_order_key(gold_sql: str, dialect: str = "sqlite") -> str | None:
    """Gold SQL with its first ORDER BY key appended as a last column, or None.

    The key lets the scorer accept any order among rows that tie on it.
    """
    tree = sqlglot.parse_one(gold_sql, read=dialect)
    order = tree.args.get("order")
    if not isinstance(tree, exp.Select) or order is None or not order.expressions:
        return None
    key = order.expressions[0].this
    aliases = {e.alias: e.this for e in tree.expressions if isinstance(e, exp.Alias)}
    if isinstance(key, exp.Literal) and key.is_int:
        target = tree.expressions[int(key.this) - 1]
        key = target.this if isinstance(target, exp.Alias) else target
    elif isinstance(key, exp.Column) and not key.table and key.name in aliases:
        key = aliases[key.name]
    return tree.select(exp.alias_(key.copy(), ORDER_KEY_ALIAS), copy=True).sql(dialect=dialect)


def _same_order_up_to_ties(projected: list[tuple], gold: list[tuple], keys: list[Any] | None) -> bool:
    if keys is None:
        return projected == gold
    start = 0
    for end in range(1, len(gold) + 1):
        if end == len(gold) or keys[end] != keys[start]:
            if Counter(projected[start:end]) != Counter(gold[start:end]):
                return False
            start = end
    return True


def compare_results(predicted: list[tuple], gold: list[tuple], ordered: bool,
                    gold_keys: list[Any] | None = None) -> tuple[bool, str | None]:
    """Return (passed, failure_reason). ``gold_keys`` marks ties for ordered checks."""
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
        target = sorted(gcol, key=_sort_key)
        options = [k for k, pcol in enumerate(pred_cols) if sorted(pcol, key=_sort_key) == target]
        if not options:
            return False, "result_mismatch"
        candidates.append(options)

    gold_counter = Counter(gold)
    same_values = False
    for count, mapping in enumerate(product(*candidates)):
        if count >= MAX_COLUMN_MAPPINGS:
            break
        if len(set(mapping)) != len(mapping):
            continue
        projected = [tuple(row[k] for k in mapping) for row in predicted]
        if Counter(projected) != gold_counter:
            continue
        if not ordered or _same_order_up_to_ties(projected, gold, gold_keys):
            return True, None
        same_values = True
    # Right rows in the wrong order is reported separately for analysis.
    return False, "order_mismatch" if same_values else "result_mismatch"


def _gold_rows(gold_sql: str, conn: Any, dialect: str, ordered: bool) -> tuple[list[tuple], list[Any] | None]:
    keyed = with_order_key(gold_sql, dialect) if ordered else None
    if keyed is None:
        return _rows(conn.execute(gold_sql).fetchall()), None
    rows = _rows(conn.execute(keyed).fetchall())
    return [row[:-1] for row in rows], [row[-1] for row in rows]


def score(predicted_sql: str, gold_sql: str, db_connection: Any, dialect: str = "sqlite",
          ordered: bool | None = None, alternatives: tuple[str, ...] | list[str] = ()) -> tuple[bool, str | None]:
    """Score one prediction. ``ordered=None`` falls back to the gold's top-level ORDER BY."""
    try:
        predicted = _rows(db_connection.execute(predicted_sql).fetchall())
    except Exception:
        _rollback(db_connection)
        return False, "predicted_sql_error"
    first_reason = None
    for candidate in (gold_sql, *alternatives):
        wants_order = has_top_level_order(candidate, dialect) if ordered is None else ordered
        try:
            gold, keys = _gold_rows(candidate, db_connection, dialect, wants_order)
        except Exception:
            _rollback(db_connection)
            return False, "gold_sql_error"
        passed, reason = compare_results(predicted, gold, ordered=wants_order, gold_keys=keys)
        if passed:
            return True, None
        first_reason = first_reason or reason
    return False, first_reason


def execution_match(predicted_sql: str, gold_sql: str, db_connection: Any) -> bool:
    """Backward-compatible boolean wrapper around :func:`score`."""
    return score(predicted_sql, gold_sql, db_connection)[0]


def _rollback(conn: Any) -> None:
    # Best effort: SQLite connections without an open transaction may refuse.
    with contextlib.suppress(Exception):
        conn.rollback()
