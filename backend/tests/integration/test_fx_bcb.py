from datetime import date
from decimal import Decimal

import httpx
import pytest

from app.providers.base import ProviderState, ProviderUnavailable
from app.providers.fx_bcb import BcbPtaxProvider
from tests.conftest import FIXTURES


def test_parses_latest_closing_bulletin_with_exact_decimal():
    seen = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["url"] = str(req.url)
        return httpx.Response(200, text=(FIXTURES / "bcb_ptax_eur.json").read_text())

    p = BcbPtaxProvider(transport=httpx.MockTransport(handler))
    r = p.fetch_latest("EUR", date(2026, 11, 27))
    assert r.brl_per_unit == Decimal("6.44130") and r.rate_date == date(2026, 11, 25) and r.bulletin == "Fechamento"
    assert "CotacaoMoedaPeriodo" in seen["url"] and "%27EUR%27" in seen["url"]
    assert p.health().live_validated is True


def test_no_closing_returns_none():
    p = BcbPtaxProvider(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"value": []})))
    assert p.fetch_latest("USD", date(2026, 11, 27)) is None


def test_http_error_sets_error_state():
    p = BcbPtaxProvider(transport=httpx.MockTransport(lambda r: httpx.Response(404, text="x")))
    with pytest.raises(ProviderUnavailable):
        p.fetch_latest("USD", date(2026, 11, 27))
    assert p.health().state == ProviderState.ERROR


def test_disabled_and_unsupported():
    with pytest.raises(ProviderUnavailable):
        BcbPtaxProvider(enabled=False).fetch_latest("USD", date(2026, 11, 27))
    with pytest.raises(ValueError):
        BcbPtaxProvider(transport=httpx.MockTransport(lambda r: httpx.Response(200))).fetch_latest("JPY", date.today())
