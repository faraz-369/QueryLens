"""Build data/chinook.db (SQLite) from the upstream Chinook PostgreSQL script.

Usage:
    python -m scripts.build_chinook_sqlite [--source data/chinook_postgres.sql] [--output data/chinook.db]

The conversion is deliberately small and deterministic:
- CREATE TABLE blocks are copied; foreign keys from later ALTER TABLE
  statements are folded into the table definitions (SQLite cannot add them later).
- INSERT statements are copied with PostgreSQL N'...' prefixes removed and
  'YYYY/M/D' date literals normalised to ISO 'YYYY-MM-DD 00:00:00' so SQLite
  date functions (strftime, date) work.
- CREATE INDEX statements are kept. Database-level statements are dropped.
"""
from __future__ import annotations

import argparse
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT / "data" / "chinook_postgres.sql"
DEFAULT_OUTPUT = ROOT / "data" / "chinook.db"

_DATE = re.compile(r"^(\d{4})/(\d{1,2})/(\d{1,2})$")
_FK = re.compile(
    r"ALTER TABLE (\w+) ADD CONSTRAINT \w+\s+FOREIGN KEY \((\w+)\) REFERENCES (\w+) \((\w+)\)",
    re.IGNORECASE,
)
_CREATE = re.compile(r"^CREATE TABLE (\w+)\s*\((.*)\)\s*$", re.IGNORECASE | re.DOTALL)


def _strip_block_comments(text: str) -> str:
    return re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)


def split_statements(text: str) -> list[str]:
    """Split on semicolons outside string literals, rewriting literals on the way.

    Removes the N prefix from N'...' literals and converts slash dates to ISO.
    """
    statements: list[str] = []
    current: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "N" and i + 1 < n and text[i + 1] == "'" and (i == 0 or not (text[i - 1].isalnum() or text[i - 1] == "_")):
            i += 1  # drop the national-character prefix
            continue
        if ch == "'":
            j = i + 1
            content: list[str] = []
            while j < n:
                if text[j] == "'":
                    if j + 1 < n and text[j + 1] == "'":
                        content.append("''")
                        j += 2
                        continue
                    break
                content.append(text[j])
                j += 1
            literal = "".join(content)
            match = _DATE.match(literal)
            if match:
                year, month, day = match.groups()
                literal = f"{year}-{int(month):02d}-{int(day):02d} 00:00:00"
            current.append(f"'{literal}'")
            i = j + 1
            continue
        if ch == ";":
            statement = "".join(current).strip()
            if statement:
                statements.append(statement)
            current = []
        else:
            current.append(ch)
        i += 1
    tail = "".join(current).strip()
    if tail:
        statements.append(tail)
    return statements


def convert(source_sql: str) -> list[str]:
    statements = split_statements(_strip_block_comments(source_sql))
    foreign_keys: dict[str, list[str]] = {}
    for statement in statements:
        match = _FK.search(statement)
        if match:
            table, column, ref_table, ref_column = match.groups()
            foreign_keys.setdefault(table, []).append(
                f"    FOREIGN KEY ({column}) REFERENCES {ref_table} ({ref_column})"
            )

    output: list[str] = []
    for statement in statements:
        upper = statement.upper()
        if upper.startswith("CREATE TABLE"):
            match = _CREATE.match(statement)
            if not match:
                raise ValueError(f"unexpected CREATE TABLE shape: {statement[:80]}")
            table, body = match.groups()
            parts = [body.rstrip().rstrip(",")] + foreign_keys.get(table, [])
            output.append(f"CREATE TABLE {table}\n(\n" + ",\n".join(parts) + "\n)")
        elif upper.startswith("INSERT INTO") or upper.startswith("CREATE INDEX"):
            output.append(statement)
        # DROP/CREATE DATABASE, \c and ALTER TABLE are intentionally skipped.
    return output


def build(source: Path = DEFAULT_SOURCE, output: Path = DEFAULT_OUTPUT) -> Path:
    statements = convert(source.read_text(encoding="utf-8"))
    tmp = output.with_suffix(".tmp")
    if tmp.exists():
        tmp.unlink()
    conn = sqlite3.connect(tmp)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        with conn:
            for statement in statements:
                conn.execute(statement)
        problems = conn.execute("PRAGMA foreign_key_check").fetchall()
        if problems:
            raise RuntimeError(f"foreign key violations after build: {problems[:5]}")
        conn.execute("VACUUM")
    finally:
        conn.close()
    tmp.replace(output)
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    path = build(args.source, args.output)
    conn = sqlite3.connect(path)
    for (table,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
        count = conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
        print(f"{table:16} {count:>6}")
    conn.close()
    print(f"Wrote {path}")


if __name__ == "__main__":
    main()
