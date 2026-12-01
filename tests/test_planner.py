from sqlsense.agent import planner


def test_attempt_self_correction_returns_canonical_sql(monkeypatch):
    monkeypatch.setattr(planner, "correct_sql", lambda *args: {
        "sql": "SELECT title FROM album", "assumptions": ["corrected"], "confidence": 0.8
    })
    corrected_sql, payload, attempts, error = planner.attempt_self_correction(
        "Show albums", "schema", "bad SQL", "syntax error",
        validator=lambda sql: sql + " LIMIT 10", max_attempts=2,
    )
    assert corrected_sql == "SELECT title FROM album LIMIT 10"
    assert payload["assumptions"] == ["corrected"]
    assert attempts == 1
    assert error is None


def test_test_mode_returns_fixture_without_api_key(monkeypatch):
    monkeypatch.setenv("SQLSENSE_TEST_MODE", "1")
    result = planner.plan_sql("List the titles of all albums in the database.", "schema")
    assert result["sql"].startswith("SELECT title")


def test_test_mode_does_not_silently_fall_through_to_live_model(monkeypatch):
    monkeypatch.setenv("SQLSENSE_TEST_MODE", "1")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    import pytest
    with pytest.raises(RuntimeError, match="not in the deterministic demo fixtures"):
        planner.plan_sql("A question not present in fixtures", "schema")
