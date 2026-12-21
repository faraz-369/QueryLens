"""Regression tests for the evaluation runner."""
import json

from eval import run_eval as runner


def test_provider_errors_are_not_counted_as_wrong_answers(monkeypatch, tmp_path):
    # Regression: a retired model id made every call raise NotFoundError, and the
    # report showed 0% accuracy as if the model had answered wrongly.
    calls = []

    def failing_plan(question, schema):
        calls.append(question)
        raise RuntimeError("model_not_found")

    monkeypatch.delenv("QUERYLENS_TEST_MODE", raising=False)
    monkeypatch.setattr(runner, "plan_sql", failing_plan)
    monkeypatch.chdir(tmp_path)
    report = runner.run_eval(limit=10)
    assert len(calls) == runner.MAX_CONSECUTIVE_PROVIDER_ERRORS
    assert report["overall"]["scored"] == 0
    assert report["overall"]["first_pass_rate"] is None
    assert report["provider_errors"] == 3 and report["not_run"] == 7
    assert "provider errors" in report["aborted_reason"]
    saved = json.loads(next((tmp_path / "eval" / "results").glob("*.json")).read_text(encoding="utf-8"))
    assert saved["aborted_reason"]


def test_rescore_reexecutes_saved_predictions_with_current_scorer():
    import sqlite3

    from eval.rescore import rescore
    from querylens.db import BUNDLED_CHINOOK
    conn = sqlite3.connect(BUNDLED_CHINOOK)
    report = {"dataset_version": "old", "results": [
        # Correct answer, different tie order: v2 scored it order_mismatch.
        {"id": "gs_024", "split": "dev", "category": "aggregation", "status": "scored", "corrections": 0,
         "first_pass": False, "with_correction": False, "failure_category": "order_mismatch",
         "predicted_sql": "SELECT country, COUNT(*) AS n FROM customer GROUP BY country ORDER BY n DESC, country DESC"},
        {"id": "gs_021", "split": "dev", "category": "ambiguous", "status": "scored", "corrections": 0,
         "first_pass": False, "with_correction": False, "failure_category": "answered_instead_of_clarifying",
         "predicted_sql": "SELECT 1"},
    ]}
    new = rescore(report, conn, "sqlite")
    assert new["results"][0]["with_correction"] is True
    assert new["results"][1]["failure_category"] == "answered_instead_of_clarifying"
    assert new["splits"]["dev"] == {"scored": 2, "first_pass": 1, "with_correction": 1,
                                    "first_pass_rate": 0.5, "with_correction_rate": 0.5}
