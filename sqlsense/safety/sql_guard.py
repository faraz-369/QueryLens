"""Deterministic SQL policy enforcement using SQLGlot's parsed AST.

The returned SQL is the canonical statement that must be executed. Callers must
never validate one string and execute the original, unvalidated string.
"""
from __future__ import annotations

from collections.abc import Iterable

import sqlglot
from sqlglot import exp


class UnsafeSQLError(ValueError):
    """Raised when a statement violates QueryPilot's read-only query policy."""


DEFAULT_ROW_LIMIT = 200
MAX_OFFSET = 10_000

# Functions that read server files/settings, change session state, sleep,
# allocate large blobs, touch sequences/locks, or load code. Names are matched
# case-insensitively. This is defence in depth, not a complete list: database
# permissions remain the security boundary.
DENIED_FUNCTIONS = frozenset({
    # PostgreSQL
    "pg_sleep", "pg_sleep_for", "pg_sleep_until", "pg_read_file", "pg_read_binary_file",
    "pg_ls_dir", "pg_stat_file", "lo_import", "lo_export", "lo_get", "dblink", "dblink_exec",
    "nextval", "setval", "currval", "pg_advisory_lock", "pg_advisory_xact_lock",
    "pg_try_advisory_lock", "pg_terminate_backend", "pg_cancel_backend", "pg_reload_conf",
    "pg_rotate_logfile", "set_config", "current_setting", "query_to_xml", "pg_notify",
    # SQLite
    "load_extension", "randomblob", "zeroblob", "readfile", "writefile", "edit",
    "fts3_tokenizer",
})

# Catalog/system objects are never queryable, even without an allowlist.
SYSTEM_SCHEMAS = frozenset({"pg_catalog", "information_schema", "pg_toast"})
SYSTEM_TABLE_PREFIXES = ("sqlite_", "pg_")

_FORBIDDEN_NODES = (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Alter, exp.Create,
                    exp.Command, exp.Merge, exp.TruncateTable)


def _function_name(node: exp.Func) -> str:
    if isinstance(node, exp.Anonymous):
        return str(node.name).lower()
    return node.sql_name().lower()


def _check_tables(tree: exp.Expression, allowed_tables: set[str] | None) -> None:
    cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        name = table.name.lower()
        schema = (table.db or "").lower()
        if not name:
            # Table-valued function or subquery source; functions are checked separately.
            continue
        if schema in SYSTEM_SCHEMAS or name.startswith(SYSTEM_TABLE_PREFIXES):
            raise UnsafeSQLError("system catalog tables are not allowed")
        if not schema and name in cte_names:
            continue
        if allowed_tables is not None and name not in allowed_tables:
            raise UnsafeSQLError(f"table '{table.name}' is not in the allowed schema")


def validate_sql(
    sql: str,
    row_limit: int = DEFAULT_ROW_LIMIT,
    dialect: str = "postgres",
    allowed_tables: Iterable[str] | None = None,
) -> str:
    """Return a normalized, read-only query with a hard maximum row limit.

    Exactly one statement is accepted. The outer statement must be a SELECT or
    a set operation (UNION / INTERSECT / EXCEPT) of SELECTs; CTEs are allowed.
    Existing LIMIT values are clamped, never trusted. When ``allowed_tables``
    is given, every referenced base table must be in it.
    """
    if not isinstance(sql, str) or not sql.strip():
        raise UnsafeSQLError("empty SQL")
    if row_limit < 1:
        raise ValueError("row_limit must be positive")
    allowed = {name.lower() for name in allowed_tables} if allowed_tables is not None else None

    try:
        statements = sqlglot.parse(sql, read=dialect)
    except Exception as exc:
        raise UnsafeSQLError("SQL could not be parsed") from exc

    statements = [statement for statement in statements if statement is not None]
    if len(statements) != 1:
        raise UnsafeSQLError("exactly one SQL statement is allowed")

    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.SetOperation)):
        raise UnsafeSQLError("only SELECT statements are allowed")

    if any(isinstance(node, _FORBIDDEN_NODES) for node in tree.walk()):
        raise UnsafeSQLError("data-changing or administrative SQL is not allowed")

    for select in tree.find_all(exp.Select):
        # SELECT INTO creates a table in PostgreSQL and is not read-only.
        if select.args.get("into") is not None:
            raise UnsafeSQLError("SELECT INTO is not allowed")
        # Disallow row-locking SELECTs (FOR UPDATE / FOR SHARE).
        if select.args.get("locks"):
            raise UnsafeSQLError("locking SELECT statements are not allowed")

    for node in tree.find_all(exp.Func):
        if _function_name(node) in DENIED_FUNCTIONS:
            raise UnsafeSQLError("potentially unsafe SQL function is not allowed")

    _check_tables(tree, allowed)

    offset = tree.args.get("offset")
    if offset is not None:
        expression = offset.expression
        if not isinstance(expression, exp.Literal) or not expression.is_int:
            raise UnsafeSQLError("OFFSET must be an integer literal")
        if int(expression.this) > MAX_OFFSET:
            raise UnsafeSQLError(f"OFFSET may not exceed {MAX_OFFSET}")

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
