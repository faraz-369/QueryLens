import json
from pathlib import Path

from fastapi import FastAPI

ROOT = Path(__file__).resolve().parents[1]


def test_backend_entrypoint_is_a_fastapi_app():
    from querylens.api.main import app

    assert isinstance(app, FastAPI)


def test_vercel_frontend_config_builds_static_site():
    config = json.loads((ROOT / "frontend" / "vercel.json").read_text(encoding="utf-8"))
    assert config["buildCommand"] == "node build.mjs"
    assert config["outputDirectory"] == "dist"
    assert (ROOT / "frontend" / "build.mjs").exists()


def test_render_blueprint_keeps_secrets_out_of_git():
    text = (ROOT / "render.yaml").read_text(encoding="utf-8")
    for secret in ("DATABASE_URL", "GROQ_API_KEY", "QUERYLENS_CORS_ORIGINS"):
        block = text.split(f"key: {secret}", 1)[1].splitlines()[1]
        assert "sync: false" in block, secret
    assert "healthCheckPath: /healthz" in text


def test_frontend_calls_configurable_api_base():
    page = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    assert 'src="config.js"' in page
    assert "API_BASE + '/v1/query'" in page and "API_BASE + '/v1/schema'" in page


def test_bare_pytest_can_import_eval_and_scripts():
    # CI runs `pytest`, not `python -m pytest`; without this setting the tests
    # that import eval/ and scripts/ fail at collection on a clean checkout.
    import tomllib

    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert "." in config["tool"]["pytest"]["ini_options"]["pythonpath"]
