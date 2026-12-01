"""Execution-based SQL evaluation helpers."""
from __future__ import annotations

from collections import Counter
from typing import Any

import sqlglot
from sqlglot import exp


def _row_values(row: Any) -> tuple[Any, ...]:
    if isinstance(row, dict):
        # Ignore aliases: evaluation compares the ordered selected values.
        return tuple(row.values())
    return tuple(row)


def execution_match(predicted_sql: str, gold_sql: str, db_connection: Any) -> bool:
    """Compare query results, preserving order when the reference orders rows.

    This is a lightweight evaluator, not a complete semantic-equivalence proof.
    It deliberately compares values rather than output aliases.
    """
    try:
        predicted_ast = sqlglot.parse_one(predicted_sql)
        gold_ast = sqlglot.parse_one(gold_sql)
        predicted_rows = [_row_values(row) for row in db_connection.execute(predicted_ast.sql()).fetchall()]
        gold_rows = [_row_values(row) for row in db_connection.execute(gold_ast.sql()).fetchall()]
    except Exception:
        try:
            db_connection.rollback()
        except Exception:
            pass
        return False

    ordered = gold_ast.find(exp.Order) is not None
    if ordered:
        return predicted_rows == gold_rows
    return Counter(predicted_rows) == Counter(gold_rows)
