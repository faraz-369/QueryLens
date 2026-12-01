"""Deterministic SQL policy enforcement using SQLGlot's parsed AST.

The returned SQL is the canonical statement that must be executed. Callers must
never validate one string and execute the original, unvalidated string.
"""
from __future__ import annotations

import sqlglot
from sqlglot import exp


class UnsafeSQLError(ValueError):
    """Raised when a statement violates QueryPilot's read-only query policy."""


DEFAULT_ROW_LIMIT = 200


def validate_sql(sql: str, row_limit: int = DEFAULT_ROW_LIMIT, dialect: str = "postgres") -> str:
    """Return a normalized, read-only SELECT with a hard maximum row limit.

    Exactly one statement is accepted. CTEs are supported when their outer
    statement is SELECT. Existing LIMIT values are clamped, never trusted.
    """
    if not isinstance(sql, str) or not sql.strip():
        raise UnsafeSQLError("empty SQL")
    if row_limit < 1:
        raise ValueError("row_limit must be positive")

    try:
        statements = sqlglot.parse(sql, read=dialect)
    except Exception as exc:
        raise UnsafeSQLError("SQL could not be parsed") from exc

    statements = [statement for statement in statements if statement is not None]
    if len(statements) != 1:
        raise UnsafeSQLError("exactly one SQL statement is allowed")

    tree = statements[0]
    if not isinstance(tree, exp.Select):
        raise UnsafeSQLError("only SELECT statements are allowed")

    forbidden = (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Alter, exp.Create, exp.Command)
    if any(isinstance(node, forbidden) for node in tree.walk()):
        raise UnsafeSQLError("data-changing or administrative SQL is not allowed")

    # SELECT INTO creates a table in PostgreSQL and is not read-only.
    if tree.args.get("into") is not None:
        raise UnsafeSQLError("SELECT INTO is not allowed")

    dangerous_functions = {"pg_sleep", "pg_read_file", "pg_read_binary_file", "pg_ls_dir",
                           "lo_import", "lo_export", "dblink", "nextval", "setval",
                           "pg_advisory_lock", "pg_advisory_xact_lock", "load_extension"}
    for node in tree.find_all(exp.Anonymous):
        if node.name.lower() in dangerous_functions:
            raise UnsafeSQLError("potentially unsafe SQL function is not allowed")

    # Disallow row-locking SELECTs (FOR UPDATE / FOR SHARE).
    if tree.args.get("locks"):
        raise UnsafeSQLError("locking SELECT statements are not allowed")

    existing_limit = tree.args.get("limit")
    if existing_limit is None:
        tree = tree.limit(row_limit)
    else:
        expression = existing_limit.expression
        if not isinstance(expression, exp.Literal) or not expression.is_int:
            raise UnsafeSQLError("LIMIT must be a positive integer literal")
        requested = int(expression.this)
        if requested < 1:
            raise UnsafeSQLError("LIMIT must be positive")
        if requested > row_limit:
            tree = tree.limit(row_limit)

    return tree.sql(dialect=dialect)
