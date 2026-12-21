from querylens.agent import planner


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
    monkeypatch.setenv("QUERYLENS_TEST_MODE", "1")
    result = planner.plan_sql("List the titles of all albums in the database.", "schema")
    assert result["sql"].startswith("SELECT title")


def test_test_mode_does_not_silently_fall_through_to_live_model(monkeypatch):
    monkeypatch.setenv("QUERYLENS_TEST_MODE", "1")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    import pytest
    with pytest.raises(RuntimeError, match="not in the deterministic demo fixtures"):
        planner.plan_sql("A question not present in fixtures", "schema")


def test_correct_sql_in_test_mode_does_not_require_api_key(monkeypatch):
    # Regression: correct_sql checked GROQ_API_KEY before the fixture shortcut.
    monkeypatch.setenv("QUERYLENS_TEST_MODE", "1")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    result = planner.correct_sql("Show me albums with a bad column", "schema", "bad", "no such column")
    assert result["sql"]


def test_self_correction_feeds_latest_failed_sql_back(monkeypatch):
    # Regression: retries re-sent the original SQL instead of the latest failed candidate.
    seen = []
    candidates = iter(["SELECT broken_1", "SELECT title FROM album"])

    def fake_correct(question, schema, failed_sql, error):
        seen.append(failed_sql)
        return {"sql": next(candidates), "assumptions": [], "confidence": 0.5}

    def validator(sql):
        if "broken" in sql:
            raise ValueError("invalid")
        return sql

    monkeypatch.setattr(planner, "correct_sql", fake_correct)
    sql, _, attempts, error = planner.attempt_self_correction("q", "s", "SELECT original", "e", validator)
    assert sql == "SELECT title FROM album" and attempts == 2 and error is None
    assert seen == ["SELECT original", "SELECT broken_1"]


def test_prompt_contains_no_golden_questions_or_answers():
    # Guards against evaluation leakage (ADR 0008).
    from eval.golden_set import GOLDEN_SET
    prompt = planner.build_planner_prompt("Table album:\n  - title (TEXT)").lower()
    for item in GOLDEN_SET:
        assert item["question"].lower() not in prompt
        if item["gold_sql"]:
            assert item["gold_sql"].lower() not in prompt


def test_payload_normalisation_handles_loose_model_output():
    result = planner._normalise({"sql": " SELECT 1 ", "assumptions": "one guess", "confidence": "7"})
    assert result == {"sql": "SELECT 1", "assumptions": ["one guess"], "confidence": 1.0,
                      "clarification_needed": False, "clarifying_questions": []}


class _FakeRateLimitError(Exception):
    pass


_FakeRateLimitError.__name__ = "RateLimitError"


def _fake_groq(monkeypatch, busy_models):
    import sys
    import types

    calls = []

    class Completions:
        def create(self, model, **kwargs):
            calls.append(model)
            if model in busy_models:
                raise _FakeRateLimitError("requests per day")
            message = types.SimpleNamespace(content='{"sql": "SELECT 1", "confidence": 0.9}')
            return types.SimpleNamespace(choices=[types.SimpleNamespace(message=message)])

    class Groq:
        def __init__(self, **kwargs):
            self.chat = types.SimpleNamespace(completions=Completions())

    monkeypatch.setitem(sys.modules, "groq", types.SimpleNamespace(Groq=Groq))
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.delenv("QUERYLENS_TEST_MODE", raising=False)
    monkeypatch.setenv("GROQ_MODEL", "primary")
    monkeypatch.setenv("GROQ_FALLBACK_MODELS", "second, third")
    return calls


def test_rate_limited_primary_falls_over_to_next_model(monkeypatch):
    # Regression: Groq's free tier caps each model at ~100 requests/day; the demo
    # stopped answering once the primary model's quota was used.
    from querylens.agent.planner import plan_sql
    calls = _fake_groq(monkeypatch, busy_models={"primary"})
    plan = plan_sql("How many tracks?", "schema")
    assert calls == ["primary", "second"]
    assert plan["model"] == "second" and plan["sql"] == "SELECT 1"


def test_all_models_rate_limited_raises_rate_limit(monkeypatch):
    import pytest

    from querylens.agent.planner import plan_sql
    calls = _fake_groq(monkeypatch, busy_models={"primary", "second", "third"})
    with pytest.raises(Exception) as info:
        plan_sql("How many tracks?", "schema")
    assert type(info.value).__name__ == "RateLimitError"
    assert calls == ["primary", "second", "third"]


def test_model_chain_dedupes_and_can_be_disabled(monkeypatch):
    from querylens.agent.planner import model_chain
    monkeypatch.setenv("GROQ_MODEL", "a")
    monkeypatch.setenv("GROQ_FALLBACK_MODELS", "b, a ,c")
    assert model_chain() == ["a", "b", "c"]
    monkeypatch.setenv("GROQ_FALLBACK_MODELS", "")
    assert model_chain() == ["a"]
