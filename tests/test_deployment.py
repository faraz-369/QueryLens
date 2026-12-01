import importlib
import tomllib
from pathlib import Path

from fastapi import FastAPI


def test_vercel_entrypoint_resolves_to_fastapi_app():
    project_root = Path(__file__).resolve().parents[1]
    pyproject = tomllib.loads((project_root / "pyproject.toml").read_text(encoding="utf-8"))
    entrypoint = pyproject["tool"]["vercel"]["entrypoint"]
    module_name, app_name = entrypoint.split(":")

    app = getattr(importlib.import_module(module_name), app_name)

    assert isinstance(app, FastAPI)
