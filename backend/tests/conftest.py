from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest

from app.core.config import Settings
from app.db.migrate import upgrade
from app.db.session import reset_engines, session_scope
from app.services.registry import reset_registries

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    s = Settings(db_path=tmp_path / "real.db", demo_db_path=tmp_path / "demo.db", exports_dir=tmp_path / "exports",
                 demo_mode=False, cj_enabled=False, fx_bcb_enabled=False, _env_file=None)
    upgrade(s.active_db_path)
    yield s
    reset_registries()
    reset_engines()


@pytest.fixture
def db(settings: Settings) -> Iterator:
    with session_scope(settings.active_db_path) as session:
        yield session


@pytest.fixture
def client(settings: Settings):
    from fastapi.testclient import TestClient

    from app.core.config import get_settings
    from app.main import create_app

    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app, base_url="http://127.0.0.1") as c:
        yield c


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class CjMock:
    """Transporte HTTP fake que segue o contrato documentado da CJ v2."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.overrides: dict[str, list[httpx.Response]] = {}

    def queue(self, path: str, *responses: httpx.Response) -> None:
        self.overrides.setdefault(path, []).extend(responses)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.replace("/api2.0/v1", "")
        self.calls.append((request.method, path))
        if self.overrides.get(path):
            return self.overrides[path].pop(0)
        if path == "/authentication/getAccessToken":
            body = json.loads(request.content)
            if body.get("apiKey") != "TEST-KEY":
                return httpx.Response(200, json={"code": 1600001, "result": False, "message": "Invalid API key",
                                                 "data": None, "requestId": "r"})
            return httpx.Response(200, json=load_fixture("cj_token.json"))
        assert request.headers.get("CJ-Access-Token") == "fake-access-token", "token ausente"
        if path == "/product/listV2":
            return httpx.Response(200, json=load_fixture("cj_list_v2.json"))
        if path == "/product/query":
            return httpx.Response(200, json=load_fixture("cj_product_query.json"))
        if path == "/logistic/freightCalculate":
            return httpx.Response(200, json=load_fixture("cj_freight.json"))
        return httpx.Response(404, json={"code": 1600101, "result": False, "message": "Interface not found"})


@pytest.fixture
def cj_mock() -> CjMock:
    return CjMock()
