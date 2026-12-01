from fastapi.testclient import TestClient

from sqlsense import db
from sqlsense.api.main import app


def test_query_endpoint_runs_fixture_and_returns_diagnostics(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLSENSE_TEST_MODE", "1")
    monkeypatch.setattr(db, "DATABASE_URL", f"sqlite:///{(tmp_path / 'api.db').as_posix()}")
    client = TestClient(app)
    response = client.post("/v1/query", json={"question": "Show the names of all artists sorted alphabetically."})
    assert response.status_code == 200
    body = response.json()
    assert body["execution_mode"] == "deterministic_fallback"
    assert body["safety_passed"] is True
    assert body["rows"]
    assert body["request_id"]


def test_ambiguous_question_returns_clarification(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLSENSE_TEST_MODE", "1")
    monkeypatch.setattr(db, "DATABASE_URL", f"sqlite:///{(tmp_path / 'ambiguous.db').as_posix()}")
    response = TestClient(app).post("/v1/query", json={"question": "Show the top selling tracks."})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "clarification_required"
