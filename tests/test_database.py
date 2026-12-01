import sqlite3

import pytest

from sqlsense import db


def test_dynamic_schema_discovery_includes_unlisted_table(tmp_path, monkeypatch):
    database = tmp_path / "custom.db"
    with sqlite3.connect(database) as conn:
        conn.executescript("CREATE TABLE departments (id INTEGER PRIMARY KEY); CREATE TABLE employees (id INTEGER, department_id INTEGER REFERENCES departments(id));")
    monkeypatch.setattr(db, "DATABASE_URL", f"sqlite:///{database.as_posix()}")
    columns, foreign_keys = db.get_schema_rows()
    assert {item["table_name"] for item in columns} == {"departments", "employees"}
    assert foreign_keys == [{"table_name": "employees", "column_name": "department_id",
                             "referenced_table_name": "departments", "referenced_column_name": "id"}]


def test_query_execution_is_read_only_and_row_limited(tmp_path, monkeypatch):
    database = tmp_path / "demo.db"
    monkeypatch.setattr(db, "DATABASE_URL", f"sqlite:///{database.as_posix()}")
    rows = db.run_readonly_query("SELECT name FROM artist LIMIT 10000", row_limit=1)
    assert len(rows) == 1
    from sqlsense.safety.sql_guard import UnsafeSQLError
    with pytest.raises(UnsafeSQLError):
        db.run_readonly_query("DELETE FROM artist")


def test_query_limit_is_applied_to_actual_execution(tmp_path, monkeypatch):
    database = tmp_path / "demo.db"
    monkeypatch.setattr(db, "DATABASE_URL", f"sqlite:///{database.as_posix()}")
    rows = db.run_readonly_query("SELECT * FROM artist", row_limit=1)
    assert len(rows) == 1
