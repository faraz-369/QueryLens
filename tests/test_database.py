import sqlite3

import pytest

from querylens import db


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
    from querylens.safety.sql_guard import UnsafeSQLError
    with pytest.raises(UnsafeSQLError):
        db.run_readonly_query("DELETE FROM artist")


def test_query_limit_is_applied_to_actual_execution(tmp_path, monkeypatch):
    database = tmp_path / "demo.db"
    monkeypatch.setattr(db, "DATABASE_URL", f"sqlite:///{database.as_posix()}")
    rows = db.run_readonly_query("SELECT * FROM artist", row_limit=1)
    assert len(rows) == 1


def test_sqlite_query_connection_is_read_only_at_driver_level(tmp_path, monkeypatch):
    database = tmp_path / "ro.db"
    monkeypatch.setattr(db, "DATABASE_URL", f"sqlite:///{database.as_posix()}")
    db.get_schema_rows()  # initialise
    conn = db._connect_sqlite_readonly()
    try:
        with pytest.raises(sqlite3.OperationalError):
            conn.execute("CREATE TABLE x (id INTEGER)")
    finally:
        conn.close()


def test_bundled_chinook_build_matches_upstream_counts(tmp_path):
    from scripts.build_chinook_sqlite import build
    path = build(output=tmp_path / "chinook.db")
    with sqlite3.connect(path) as conn:
        counts = {t: conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
                  for (t,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert counts == {"album": 347, "artist": 275, "customer": 59, "employee": 8, "genre": 25,
                          "invoice": 412, "invoice_line": 2240, "media_type": 5, "playlist": 18,
                          "playlist_track": 8715, "track": 3503}
        # Apostrophes and N'' literals survive; dates are ISO so SQLite date functions work.
        assert conn.execute("SELECT COUNT(*) FROM artist WHERE name = 'Guns N'' Roses'").fetchone()[0] == 1
        assert conn.execute("SELECT strftime('%Y', MIN(invoice_date)) FROM invoice").fetchone()[0] == "2021"


def test_runaway_query_is_interrupted_by_deadline(monkeypatch):
    # Cross-join explosions pass the AST policy; the execution deadline must stop them.
    monkeypatch.setattr(db, "DATABASE_URL", f"sqlite:///{db.BUNDLED_CHINOOK.as_posix()}")
    with pytest.raises(sqlite3.OperationalError):
        db.run_readonly_query("SELECT COUNT(*) FROM track a, track b, track c", timeout_ms=200)


def test_schema_rows_are_cached_per_database(tmp_path, monkeypatch):
    calls = []
    real = db._discover_schema_rows
    monkeypatch.setattr(db, "_discover_schema_rows", lambda: calls.append(1) or real())
    monkeypatch.setattr(db, "SCHEMA_CACHE_SECONDS", 60.0)
    monkeypatch.setattr(db, "DATABASE_URL", f"sqlite:///{(tmp_path / 'cache.db').as_posix()}")
    db.clear_schema_cache()
    db.get_schema_rows()
    db.get_schema_rows()
    assert len(calls) == 1
    monkeypatch.setattr(db, "DATABASE_URL", f"sqlite:///{(tmp_path / 'other.db').as_posix()}")
    db.get_schema_rows()
    assert len(calls) == 2


def test_postgres_values_are_json_friendly():
    from datetime import datetime
    from decimal import Decimal
    assert db._json_value(Decimal("1.98")) == 1.98
    assert db._json_value(datetime(2021, 1, 1)) == "2021-01-01T00:00:00"
    assert db._json_value("x") == "x"


def test_psycopg_is_imported_at_module_load():
    # Regression: a lazy `import psycopg` inside _pg_connect raced under concurrent
    # first requests and raised "ImportError: cannot import name Row".
    import inspect

    import querylens.db as db
    assert db.psycopg.__name__ == "psycopg"
    assert "import psycopg" not in inspect.getsource(db._pg_connect)
