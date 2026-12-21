"""Build model context from live database metadata."""
from __future__ import annotations

from typing import Any

from querylens.db import get_schema_rows


def get_schema_context() -> str:
    columns, foreign_keys = get_schema_rows()
    return format_schema_context(columns, foreign_keys)


def format_schema_context(columns: list[dict[str, Any]], foreign_keys: list[dict[str, Any]]) -> str:
    if not columns:
        return "No accessible tables or columns were discovered. Do not invent schema objects."

    columns_by_table: dict[str, list[dict[str, Any]]] = {}
    for column in columns:
        columns_by_table.setdefault(column["table_name"], []).append(column)

    fk_by_table: dict[str, list[dict[str, Any]]] = {}
    for fk in foreign_keys:
        fk_by_table.setdefault(fk["table_name"], []).append(fk)

    lines: list[str] = []
    for table in sorted(columns_by_table):
        lines.append(f"Table {table}:")
        for column in columns_by_table[table]:
            fk = next((item for item in fk_by_table.get(table, []) if item["column_name"] == column["column_name"]), None)
            suffix = f" [FK -> {fk['referenced_table_name']}.{fk['referenced_column_name']}]" if fk else ""
            lines.append(f"  - {column['column_name']} ({column['data_type']}){suffix}")
        lines.append("")
    lines.append("Foreign key relationships:")
    for fk in foreign_keys:
        lines.append(f"  - {fk['table_name']}.{fk['column_name']} -> {fk['referenced_table_name']}.{fk['referenced_column_name']}")
    return "\n".join(lines).strip()
