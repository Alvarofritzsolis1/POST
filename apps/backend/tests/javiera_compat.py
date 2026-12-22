"""Exercise retired routes in a separate test app, never in production."""
from importlib import import_module

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import app
from test_control_api import environment


@pytest.fixture
def env(monkeypatch):
    with environment(monkeypatch) as production_env:
        yield from compatibility_client(production_env)


def compatibility_client(production_env):
    _, sessions = production_env
    legacy = FastAPI(middleware=app.user_middleware, exception_handlers=app.exception_handlers)
    legacy.dependency_overrides.update(app.dependency_overrides)
    for module in (
        "api", "studio_export", "studio_original", "v166_api", "v17_api",
        "v18_api", "v19_api", "v192_api", "v193_api", "v194_api",
        "v195_api", "review", "layout_api", "workbook_api",
    ):
        legacy.include_router(import_module("app.javiera_" + module).router)
    legacy.include_router(app.router)
    with TestClient(legacy) as client:
        yield client, sessions
