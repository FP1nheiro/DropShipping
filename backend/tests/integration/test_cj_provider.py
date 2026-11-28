from decimal import Decimal

import httpx
import pytest

from app.providers.base import AuthError, ProviderState, ProviderUnavailable, QuotaExhausted, ShippingRequest
from app.providers.cj import CjProvider, parse_aging, parse_price_range


def make(cj_mock, *, key="TEST-KEY", enabled=True, budget=5000, spent=lambda: 0, usage=None):
    return CjProvider(api_key=key, enabled=enabled, transport=httpx.MockTransport(cj_mock), daily_points_budget=budget,
                      points_spent_today=spent, on_usage=usage, sleep=lambda s: None)


def test_states_without_credentials(cj_mock):
    assert make(cj_mock, enabled=False).health().state == ProviderState.DISABLED
    h = make(cj_mock, key="").health()
    assert h.state == ProviderState.MISSING_CREDENTIALS and not h.live_validated
    with pytest.raises(ProviderUnavailable):
        make(cj_mock, key="").discover("x")


def test_ready_but_not_live_validated_until_real_response(cj_mock):
    p = make(cj_mock)
    h = p.health()
    assert h.state == ProviderState.READY and h.live_validated is False
    assert "NÃO validada" in h.message


def test_discover_parses_contract_and_paginates(cj_mock):
    usage = []
    p = make(cj_mock, usage=lambda *a: usage.append(a))
    page = p.discover("drawer organizer")
    assert [i.external_id for i in page.items] == ["FIXTURE-PID-1", "FIXTURE-PID-2"]
    first = page.items[0]
    assert first.price_min == Decimal("2.15") and first.price_max == Decimal("3.40") and first.currency == "USD"
    assert first.listed_num == 120 and first.warehouse_inventory == 900
    assert page.next_cursor == "2" and page.total == 3
    # token obtido uma vez e reutilizado; pontos registrados por operação
    assert cj_mock.calls[0] == ("POST", "/authentication/getAccessToken")
    ops = [u[0] for u in usage]
    assert ops == ["getAccessToken", "listV2"] and usage[1][3] == 50
    p.discover("drawer organizer", "2")
    assert [c for c in cj_mock.calls if c[1] == "/authentication/getAccessToken"].__len__() == 1


def test_product_detail_variants_and_inventory(cj_mock):
    d = make(cj_mock).get_product("FIXTURE-PID-1")
    v = d.variants[0]
    assert v.external_variant_id == "FIXTURE-VID-1" and v.price == Decimal("2.15") and v.weight_g == Decimal("180.0")
    assert {i["country_code"]: i["quantity"] for i in v.inventories} == {"CN": 800, "US": 0}


def test_freight_quote_is_read_only_post(cj_mock):
    opts = make(cj_mock).quote_shipping(ShippingRequest("FIXTURE-VID-1", "CN", "US", "10001"))
    assert opts[0].cost == Decimal("3.75") and (opts[0].days_min, opts[0].days_max) == (6, 9)
    assert ("POST", "/logistic/freightCalculate") in cj_mock.calls


def test_invalid_key_raises_auth_error_and_sets_error_state(cj_mock):
    p = make(cj_mock, key="WRONG")
    with pytest.raises(AuthError):
        p.discover("x")
    assert p.health().state == ProviderState.ERROR


def test_http_401_no_retry(cj_mock):
    cj_mock.queue("/authentication/getAccessToken", httpx.Response(401, json={}))
    with pytest.raises(AuthError):
        make(cj_mock).discover("x")
    assert len(cj_mock.calls) == 1


def test_429_points_exhausted_after_retries(cj_mock):
    p = make(cj_mock)
    p.discover("warm")  # token
    body = {"code": 429, "result": False, "message": "Insufficient API points"}
    cj_mock.queue("/product/listV2", *[httpx.Response(429, json=body, headers={"Retry-After": "1"})] * 3)
    with pytest.raises(QuotaExhausted):
        p.discover("x")


def test_rate_limit_code(cj_mock):
    p = make(cj_mock)
    cj_mock.queue("/product/listV2", httpx.Response(200, json={"code": 1600200, "result": False, "message": "Too much"}))
    with pytest.raises(ProviderUnavailable) as e:
        p.discover("x")
    assert "1600200" in e.value.message


def test_transient_500_then_success(cj_mock):
    p = make(cj_mock)
    cj_mock.queue("/product/listV2", httpx.Response(503, text="busy"))
    assert len(p.discover("x").items) == 2


def test_timeout_retries_then_fails(cj_mock):
    def boom(request):
        raise httpx.ConnectTimeout("t", request=request)

    p = CjProvider(api_key="TEST-KEY", enabled=True, transport=httpx.MockTransport(boom), sleep=lambda s: None)
    with pytest.raises(ProviderUnavailable):
        p.discover("x")


def test_local_points_budget_enforced(cj_mock):
    p = make(cj_mock, budget=40)
    with pytest.raises(QuotaExhausted):
        p.discover("x")  # listV2 custa 50 > 40
    assert make(cj_mock, budget=40, spent=lambda: 40).health().state == ProviderState.QUOTA_EXHAUSTED


def test_points_info_remaining_respected(cj_mock):
    p = make(cj_mock)
    p.discover("x")
    p._last_points = {"remaining": 5}
    with pytest.raises(QuotaExhausted):
        p.get_product("FIXTURE-PID-1")


def test_allowlist_blocks_mutating_paths(cj_mock):
    p = make(cj_mock)
    with pytest.raises(ValueError):
        p._call("/shopping/order/createOrderV2", body={})


def test_not_found_returns_none(cj_mock):
    p = make(cj_mock)
    cj_mock.queue("/product/query", httpx.Response(200, json={"code": 1602001, "result": False, "message": "Product not found"}))
    assert p.get_product("nope") is None


@pytest.mark.parametrize("v,exp", [("7.45", ("7.45", "7.45")), ("2.15-3.40", ("2.15", "3.40")), ("", (None, None)), (None, (None, None))])
def test_price_range(v, exp):
    lo, hi = parse_price_range(v)
    assert (str(lo) if lo is not None else None, str(hi) if hi is not None else None) == exp


def test_aging():
    assert parse_aging("2-5") == (2, 5) and parse_aging("7") == (7, 7) and parse_aging(None) == (None, None)


def test_concurrent_calls_cannot_overspend_local_budget(cj_mock):
    """Pesquisa + cotação manual simultâneas: só cabe 1 chamada de 10 pontos no orçamento."""
    import threading
    import time

    spent = {"n": 0}

    def usage(op, status, code, points, ms, ok):
        spent["n"] += points

    def slow(request):
        time.sleep(0.05)  # alarga a janela entre checagem de saldo e registro do uso
        return cj_mock(request)

    p = CjProvider(api_key="TEST-KEY", enabled=True, transport=httpx.MockTransport(slow), daily_points_budget=10,
                   points_spent_today=lambda: spent["n"], on_usage=usage, sleep=lambda s: None)
    p._min_interval = 0
    results: list[str] = []

    def worker():
        try:
            p.get_product("FIXTURE-PID-1")
            results.append("ok")
        except QuotaExhausted:
            results.append("quota")

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == ["ok", "quota"] and spent["n"] == 10


def test_budget_is_reserved_across_processes(cj_mock, settings):
    """API e scheduler são processos distintos (lock e buffer próprios): a reserva no razão compartilhado
    impede que os dois gastem o mesmo saldo. Cada provider/recorder aqui simula um processo."""
    import threading
    import time

    from app.services.registry import UsageRecorder

    def slow(request):
        time.sleep(0.05)
        return cj_mock(request)

    providers = []
    for run_id in (1, None):  # pipeline (uso em buffer) + cotação manual da API (uso gravado na hora)
        rec = UsageRecorder(settings.active_db_path, "cj")
        rec.run_id = run_id
        p = CjProvider(api_key="TEST-KEY", enabled=True, transport=httpx.MockTransport(slow), daily_points_budget=10,
                       points_spent_today=rec.spent_today, reserve_points=rec.reserve, on_usage=rec,
                       sleep=lambda s: None)
        p._min_interval = 0
        providers.append(p)
    results: list[str] = []
    barrier = threading.Barrier(2)

    def worker(p):
        barrier.wait()
        try:
            p.get_product("FIXTURE-PID-1")
            results.append("ok")
        except QuotaExhausted:
            results.append("quota")

    threads = [threading.Thread(target=worker, args=(p,)) for p in providers]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == ["ok", "quota"]
    assert UsageRecorder(settings.active_db_path, "cj").spent_today() == 10
