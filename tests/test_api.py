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


def test_rate_limit_returns_429_with_retry_after(tmp_path, monkeypatch):
    from sqlsense.api import main, rate_limit
    monkeypatch.setenv("SQLSENSE_TEST_MODE", "1")
    monkeypatch.setattr(db, "DATABASE_URL", f"sqlite:///{(tmp_path / 'rl.db').as_posix()}")
    monkeypatch.setattr(main, "limiter", rate_limit.RateLimiter(per_minute=1, daily_budget=0))
    client = TestClient(app)
    question = {"question": "Show the names of all artists sorted alphabetically."}
    assert client.post("/v1/query", json=question).status_code == 200
    blocked = client.post("/v1/query", json=question)
    assert blocked.status_code == 429
    assert blocked.json()["detail"]["code"] == "rate_limited"
    assert int(blocked.headers["Retry-After"]) >= 1


def test_daily_budget_is_enforced():
    from sqlsense.api.rate_limit import RateLimiter
    limiter = RateLimiter(per_minute=0, daily_budget=2)
    assert limiter.check("a")[0] and limiter.check("b")[0]
    allowed, _, reason = limiter.check("c")
    assert not allowed and reason == "daily_budget_exhausted"


def test_sliding_window_frees_capacity_after_window():
    from sqlsense.api.rate_limit import RateLimiter
    now = [0.0]
    limiter = RateLimiter(per_minute=1, daily_budget=0, clock=lambda: now[0])
    assert limiter.check("a")[0]
    assert not limiter.check("a")[0]
    now[0] = 61.0
    assert limiter.check("a")[0]


def test_model_sql_referencing_unknown_table_is_rejected(tmp_path, monkeypatch):
    # The discovered schema is the allowlist: a plan touching other tables fails closed.
    from sqlsense.agent import fixtures
    monkeypatch.setenv("SQLSENSE_TEST_MODE", "1")
    monkeypatch.setattr(db, "DATABASE_URL", f"sqlite:///{(tmp_path / 'allow.db').as_posix()}")
    monkeypatch.setitem(fixtures.FALLBACK_PLANS, "read the secrets", {
        "sql": "SELECT * FROM secrets", "assumptions": [], "confidence": 0.5,
        "clarification_needed": False, "clarifying_questions": [],
    })
    response = TestClient(app).post("/v1/query", json={"question": "read the secrets"})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "unsafe_or_invalid_sql"


def test_schema_endpoint_lists_discovered_tables(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATABASE_URL", f"sqlite:///{(tmp_path / 'schema.db').as_posix()}")
    body = TestClient(app).get("/v1/schema").json()
    names = {table["name"] for table in body["tables"]}
    assert {"artist", "album", "track"} <= names
    assert "album.artist_id -> artist.artist_id" in body["relationships"]


def test_response_reports_prompt_version(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLSENSE_TEST_MODE", "1")
    monkeypatch.setattr(db, "DATABASE_URL", f"sqlite:///{(tmp_path / 'pv.db').as_posix()}")
    body = TestClient(app).post("/v1/query", json={"question": "Show the names of all artists sorted alphabetically."}).json()
    assert body["prompt_version"].startswith("planner-")
    assert body["model"] is None


def test_forwarded_for_uses_proxy_observed_address(monkeypatch):
    from starlette.requests import Request

    from sqlsense.api.rate_limit import client_id
    scope = {"type": "http", "headers": [(b"x-forwarded-for", b"6.6.6.6, 203.0.113.9")], "client": ("10.0.0.1", 1)}
    monkeypatch.delenv("SQLSENSE_TRUST_PROXY", raising=False)
    assert client_id(Request(scope)) == "10.0.0.1"
    monkeypatch.setenv("SQLSENSE_TRUST_PROXY", "1")
    assert client_id(Request(scope)) == "203.0.113.9"


def test_cors_allows_only_configured_origins(monkeypatch):
    import importlib

    from sqlsense.api import main
    monkeypatch.setenv("SQLSENSE_CORS_ORIGINS", "https://querypilot.vercel.app/")
    reloaded = importlib.reload(main)
    try:
        client = TestClient(reloaded.app)
        ok = client.options("/v1/query", headers={
            "Origin": "https://querypilot.vercel.app", "Access-Control-Request-Method": "POST"})
        assert ok.headers.get("access-control-allow-origin") == "https://querypilot.vercel.app"
        bad = client.options("/v1/query", headers={
            "Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
        assert "access-control-allow-origin" not in bad.headers
    finally:
        monkeypatch.delenv("SQLSENSE_CORS_ORIGINS")
        importlib.reload(main)


def test_readyz_reports_database(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATABASE_URL", f"sqlite:///{(tmp_path / 'ready.db').as_posix()}")
    body = TestClient(app).get("/readyz").json()
    assert body["status"] == "ready" and body["database"] == "sqlite"


def test_frontend_is_served_locally():
    client = TestClient(app)
    assert "QueryPilot" in client.get("/").text
    assert "QUERYPILOT_API_BASE" in client.get("/config.js").text


def test_forwarded_for_respects_trusted_hop_count(monkeypatch):
    from starlette.requests import Request

    from sqlsense.api.rate_limit import client_id
    scope = {"type": "http", "headers": [(b"x-forwarded-for", b"6.6.6.6, 198.51.100.7, 10.1.1.1")],
             "client": ("10.0.0.1", 1)}
    monkeypatch.setenv("SQLSENSE_TRUST_PROXY", "1")
    monkeypatch.setenv("SQLSENSE_TRUSTED_PROXY_HOPS", "2")
    assert client_id(Request(scope)) == "198.51.100.7"
