import time

from pydantic import SecretStr

from tests.integration.helpers import seed_real_like

ORIGIN = {"Origin": "http://127.0.0.1:3000"}


def test_health_and_mode(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200 and r.json()["mode"] == "real" and r.headers["X-Request-ID"]


def test_rejects_foreign_host(client):
    r = client.get("/api/v1/health", headers={"Host": "evil.example.com"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_host"


def test_rejects_cross_origin_writes(client):
    r = client.post("/api/v1/watchlist", json={"product_id": 1}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden_origin"
    r = client.post("/api/v1/watchlist", json={"product_id": 1}, headers={"Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 403


def test_structured_404_with_request_id(client):
    body = client.get("/api/v1/opportunities/999").json()
    assert body["error"]["code"] == "not_found" and body["error"]["request_id"]


def test_validation_error_shape(client):
    r = client.get("/api/v1/runs?page_size=1000")
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_failed"


def test_settings_never_expose_secret(client, settings):
    settings.cj_api_key = SecretStr("fake-key-SUPERSECRETVALUE")
    r = client.get("/api/v1/settings")
    assert "SUPERSECRET" not in r.text and r.json()["environment"]["cj_api_key"] == "configurada"
    assert "SUPERSECRET" not in client.get("/api/v1/providers").text


def test_settings_update_validated(client):
    r = client.put("/api/v1/settings", json={"reserve_brl": "400"}, headers=ORIGIN)
    assert r.status_code == 422
    r = client.put("/api/v1/settings", json={"countries": ["US", "PT"], "margin_target": "0.3"}, headers=ORIGIN)
    assert r.status_code == 200 and r.json()["config"]["countries"] == ["US", "PT"]
    assert client.put("/api/v1/settings", json={"hack": 1}, headers=ORIGIN).status_code == 422


def test_assumption_update(client):
    r = client.put("/api/v1/settings/assumptions", json={"market": "*", "key": "gateway_fee_pct", "value": "4"}, headers=ORIGIN)
    assert r.status_code == 422
    r = client.put("/api/v1/settings/assumptions", json={"market": "DE", "key": "collected_tax_rate", "value": "0.19",
                                                         "evidence_type": "observed",
                                                         "source_url": "https://taxation-customs.ec.europa.eu/"}, headers=ORIGIN)
    assert r.status_code == 200
    r = client.put("/api/v1/settings/assumptions", json={"market": "*", "key": "gateway_fee_pct", "value": "0.04",
                                                         "source_url": "http://127.0.0.1/x"}, headers=ORIGIN)
    assert r.status_code == 422


def test_money_assumption_rejects_unsupported_currency(client):
    """Moeda fora do conjunto suportado derrubaria a pesquisa ao montar Money: recusada ao salvar."""
    url = "/api/v1/settings/assumptions"
    r = client.put(url, json={"market": "*", "key": "gateway_fee_fixed", "value": "0.30", "currency": "ZZZ"}, headers=ORIGIN)
    assert r.status_code == 422 and "currency" in r.json()["error"]["message"]
    r = client.put(url, json={"market": "*", "key": "gateway_fee_fixed", "value": "0.30", "currency": "eur"}, headers=ORIGIN)
    assert r.status_code == 200
    r = client.put(url, json={"market": "*", "key": "gateway_fee_pct", "value": "0.04", "currency": "ZZZ"}, headers=ORIGIN)
    assert r.status_code == 200  # percentual: moeda irrelevante, não é gravada


def test_scenario_spec_example_via_api(client):
    body = {"price_final": {"amount": "30", "currency": "USD"}, "product_cost": {"amount": "4", "currency": "USD"},
            "shipping_cost": {"amount": "4", "currency": "USD"}, "collected_tax_rate": "0", "gateway_pct": "0",
            "gateway_fixed": {"amount": "3", "currency": "USD"}, "other_variable": {"amount": "3", "currency": "USD"},
            "cac": {"amount": "6", "currency": "USD"}, "fixed_costs_period_brl": "100", "fx_overrides": {"USD": "5.50"},
            "cash": {"capital_brl": "230", "orders_per_day": 2, "days": 10, "upfront_per_order_brl": "44",
                     "ad_spend_per_order_brl": "33", "net_receipt_per_order_brl": "150", "payout_hold_days": 7}}
    r = client.post("/api/v1/scenarios/calculate", json=body, headers=ORIGIN)
    v = r.json()["scenario"]["values"]
    assert v["contribuicao_pre_ads"] == "16.00" and v["contribuicao_pos_ads"] == "10.00" and v["pedidos_meta"] == 39
    assert r.json()["capacity_orders"] == 5  # R$230 / (US$8 * 5.50)
    assert r.json()["cash_projection"]["alert"]


def test_scenario_requires_explicit_gateway_fees(client):
    """Omitir as taxas do gateway não pode virar "gateway grátis": 422; zero explícito é aceito."""
    body = {"price_final": {"amount": "30", "currency": "USD"}, "product_cost": {"amount": "4", "currency": "USD"},
            "shipping_cost": {"amount": "4", "currency": "USD"}, "collected_tax_rate": "0", "fx_overrides": {"USD": "5.50"}}
    url = "/api/v1/scenarios/calculate"
    assert client.post(url, json=body, headers=ORIGIN).status_code == 422
    assert client.post(url, json={**body, "gateway_pct": "0.04"}, headers=ORIGIN).status_code == 422
    ok = client.post(url, json={**body, "gateway_pct": "0", "gateway_fixed": {"amount": "0", "currency": "USD"}},
                     headers=ORIGIN)
    assert ok.status_code == 200 and ok.json()["scenario"]["values"]["contribuicao_pre_ads"] == "22.00"


def test_import_preview_commit_and_idempotency(client):
    csv = ("base,quote,rate,rate_date,source,source_url\nUSD,BRL,5.40,2026-11-27,bcb_manual,https://www.bcb.gov.br/\n"
           "EUR,BRL,-1,2026-11-27,x,\n")
    files = {"file": ("fx.csv", csv, "text/csv")}
    pv = client.post("/api/v1/imports/preview", data={"kind": "fx"}, files=files, headers=ORIGIN).json()
    assert pv["rows_invalid"] == 1 and pv["errors"][0]["row"] == 3
    r = client.post("/api/v1/imports/commit", data={"kind": "fx", "token": pv["token"]}, files=files, headers=ORIGIN)
    assert r.status_code == 422
    r = client.post("/api/v1/imports/commit", data={"kind": "fx", "token": pv["token"], "allow_partial": "true"},
                    files=files, headers=ORIGIN)
    assert r.json()["rows_imported"] == 1
    r = client.post("/api/v1/imports/commit", data={"kind": "fx", "token": pv["token"], "allow_partial": "true"},
                    files=files, headers=ORIGIN)
    assert r.json()["status"] == "already_imported"


def test_upload_too_large(client, settings):
    settings.max_upload_bytes = 100
    r = client.post("/api/v1/imports/preview", data={"kind": "fx"}, files={"file": ("a.csv", "x" * 500)}, headers=ORIGIN)
    assert r.status_code == 413


def test_template_download(client):
    r = client.get("/api/v1/imports/templates/products.csv")
    assert r.status_code == 200 and r.text.startswith("product_name,")


def wait_run(client, rid, timeout=20):
    deadline = time.time() + timeout
    while time.time() < deadline:
        st = client.get(f"/api/v1/runs/{rid}").json()
        if st["status"] in ("completed", "partial", "failed", "canceled"):
            return st
        time.sleep(0.2)
    raise AssertionError("execução não terminou")


def test_run_lifecycle_report_review_watchlist(client, db):
    seed_real_like(db)
    db.commit()
    r = client.post("/api/v1/runs", json={"countries": ["US"], "discover": False}, headers=ORIGIN)
    assert r.status_code == 202
    st = wait_run(client, r.json()["id"])
    assert st["status"] in ("completed", "partial") and st["counters"]["analyzed"] >= 2
    lst = client.get("/api/v1/opportunities?market=US&sort=score_adjusted").json()
    assert lst["total"] >= 2 and lst["items"][0]["status"] == "review_ready"
    blocked = client.get("/api/v1/opportunities?status=blocked").json()["items"]
    assert blocked and blocked[0]["score_adjusted"] is not None or blocked
    # filtros numéricos
    assert client.get("/api/v1/opportunities?min_margin=0.99").json()["total"] == 0
    oid = lst["items"][0]["id"]
    detail = client.get(f"/api/v1/opportunities/{oid}").json()
    assert detail["breakdown"]["dimensions"]["demand"]["evidence_ids"] and detail["evidence"]
    assert isinstance(detail["suggested_price"], str)  # dinheiro nunca como float
    # revisão humana
    bad = client.post(f"/api/v1/opportunities/{blocked[0]['id']}/review", json={"decision": "approved_for_test"}, headers=ORIGIN)
    assert bad.status_code == 409
    ok = client.post(f"/api/v1/opportunities/{oid}/review", json={"decision": "approved_for_test", "author": "teste"}, headers=ORIGIN)
    assert ok.json()["status"] == "approved_for_test"
    # relatórios
    md = client.get(f"/api/v1/reports/{st['id']}?format=markdown").text
    assert "Oportunidades prontas" in md and "não é probabilidade" in md
    csv = client.get(f"/api/v1/reports/{st['id']}?format=csv").text
    assert csv.lstrip("﻿").startswith("opportunity_id,")
    # watchlist
    w = client.post("/api/v1/watchlist", json={"product_id": detail["product_id"], "market": "US"}, headers=ORIGIN)
    assert w.status_code == 201
    assert client.post("/api/v1/watchlist", json={"product_id": detail["product_id"], "market": "US"}, headers=ORIGIN).status_code == 409
    wid = w.json()["id"]
    assert client.patch(f"/api/v1/watchlist/{wid}", json={"note": "acompanhar"}, headers=ORIGIN).json()["note"] == "acompanhar"
    assert client.delete(f"/api/v1/watchlist/{wid}", headers=ORIGIN).status_code == 200
    # dashboard/markets/suppliers/products
    assert client.get("/api/v1/dashboard").json()["latest_run"]["id"] == st["id"]
    us = [m for m in client.get("/api/v1/markets").json()["items"] if m["code"] == "US"][0]
    assert us["opportunities_evaluated"] >= 2
    sup = client.get("/api/v1/suppliers").json()["items"][0]
    assert client.get(f"/api/v1/suppliers/{sup['id']}/listings").json()["total"] >= 1
    p = client.get(f"/api/v1/products/{detail['product_id']}").json()
    assert p["shipping_quotes"] and p["competitors"] and p["signals"]


def test_concurrent_run_conflict_and_cancel(client):
    from app.db.session import session_scope
    from app.models import JobRun

    r1 = client.post("/api/v1/runs", json={"discover": False}, headers=ORIGIN)
    assert r1.status_code == 202
    wait_run(client, r1.json()["id"])
    # execução queued fictícia -> conflito e cancelamento direto
    from app.core.config import get_settings

    s = client.app.dependency_overrides[get_settings]()
    with session_scope(s.active_db_path) as db:
        db.add(JobRun(trigger="manual", status="queued", params={}))
    r2 = client.post("/api/v1/runs", json={}, headers=ORIGIN)
    assert r2.status_code == 409
    rid = r2.json()["error"]["details"]["run_id"]
    assert client.post(f"/api/v1/runs/{rid}/cancel", headers=ORIGIN).json()["status"] == "canceled"
    assert client.post(f"/api/v1/runs/{rid}/cancel", headers=ORIGIN).status_code == 409


def test_shipping_quote_honest_when_unsupported(client, db):
    seed_real_like(db)
    db.commit()
    r = client.post("/api/v1/shipping/quote", json={"listing_id": 1, "dest_country": "US"}, headers=ORIGIN).json()
    assert r["supported"] is False and "CSV" in r["message"]


def test_no_purchase_or_ads_routes(client):
    paths = " ".join(client.get("/openapi.json").json()["paths"]).lower()
    for forbidden in ("order", "pay", "cart", "checkout", "campaign", "publish", "dispute"):
        assert forbidden not in paths


def test_markets_median_competitor_price_converted_to_market_currency():
    from datetime import date
    from decimal import Decimal

    from app.api.routes_core import _median_in
    from app.services.finance import FxQuote, FxTable

    fx = FxTable()
    fx.add(FxQuote("USD", "BRL", Decimal("5.00"), date(2026, 11, 27), "test"))
    fx.add(FxQuote("GBP", "BRL", Decimal("6.50"), date(2026, 11, 27), "test"))
    # 10 GBP = 13 USD; mediana de [10, 13, 20] USD = 13
    med, skipped = _median_in(fx, [(Decimal("10"), "USD"), (Decimal("10"), "GBP"), (Decimal("20"), "USD")], "USD")
    assert med == Decimal("13") and skipped == 0
    # moeda sem câmbio é excluída e contada, nunca somada como se fosse a moeda do mercado
    med, skipped = _median_in(fx, [(Decimal("10"), "USD"), (Decimal("999"), "JPY")], "USD")
    assert med == Decimal("10") and skipped == 1
    assert _median_in(fx, [], "USD") == (None, 0)


def test_empty_canceled_run_does_not_hide_previous_ranking(client, db):
    from app.models import JobRun

    seed_real_like(db)
    db.commit()
    r = client.post("/api/v1/runs", json={"countries": ["US"], "discover": False}, headers=ORIGIN)
    good = wait_run(client, r.json()["id"])
    db.add(JobRun(kind="research", trigger="manual", status="canceled", params={}))
    db.commit()
    lst = client.get("/api/v1/opportunities").json()
    assert lst["run_id"] == good["id"] and lst["total"] >= 1
    assert client.get("/api/v1/markets").json()["run_id"] == good["id"]


def test_fx_age_uses_source_rate_date_with_weekend_tolerance(db):
    from datetime import date, timedelta
    from decimal import Decimal

    from app.db.base import utcnow
    from app.models import Evidence, FxRate
    from app.services.analysis import fx_age_h, load_fx

    ev = Evidence(provider="test", evidence_type="observed", collected_at=utcnow())
    db.add(ev)
    db.flush()
    today = date.today()
    old = FxRate(base="USD", quote="BRL", rate=Decimal("5.5"), rate_date=today - timedelta(days=20), source="csv",
                 evidence_id=ev.id, collected_at=utcnow())
    db.add(old)
    db.flush()
    assert fx_age_h(old) > 24 * 10  # importado hoje, mas a cotação é de 20 dias atrás
    fx, rows = load_fx(db, max_age_hours=24)
    assert ("USD", "BRL") not in rows
    # sexta 27/11/2026 → segunda 30/11/2026 08:00: fim de semana não conta como atraso
    from datetime import datetime

    import app.services.analysis as an

    fri = FxRate(base="EUR", quote="BRL", rate=Decimal("6"), rate_date=date(2026, 11, 27), source="bcb",
                 evidence_id=ev.id, collected_at=datetime(2026, 11, 30, 7, 0))
    orig = an._now
    an._now = lambda: datetime(2026, 11, 30, 8, 0)
    try:
        assert fx_age_h(fri) <= 24  # ~8h úteis desde o fim do dia da cotação
        fri.rate_date = date(2026, 11, 24)  # terça anterior: claramente vencida
        assert fx_age_h(fri) > 24
    finally:
        an._now = orig


def test_manual_cj_quote_uses_stocked_origin(client, db):
    """Cotação manual de variante CJ sem origem: usa o armazém com estoque (não CN fixo); operador pode escolher."""
    from decimal import Decimal

    from app.api.common import registry_dep
    from app.providers.base import ProviderHealth, ProviderState
    from app.services import catalog

    ev = catalog.new_evidence(db, provider="cj", evidence_type="observed")
    prod = catalog.upsert_product(db, name="Organizador CJ", category="casa", provider="cj", external_id="PID-X")
    var = catalog.upsert_variant(db, prod, sku="VID-X")
    sup = catalog.get_or_create_supplier(db, "CJdropshipping", "cj")
    lst = catalog.upsert_listing(db, supplier=sup, variant=var, provider="cj", external_id="PID-X",
                                 external_variant_id="VID-X", price=Decimal("4"), currency="USD",
                                 origin_country=None, url=None, evidence=ev)
    catalog.add_inventory(db, lst, country_code="CN", quantity=0, evidence=ev)
    catalog.add_inventory(db, lst, country_code="DE", quantity=40, evidence=ev)
    db.commit()
    seen: list = []

    class FakeCj:
        def health(self):
            return ProviderHealth("cj", ProviderState.READY, "ok", [], live_validated=True)

        def quote_shipping(self, req):
            seen.append(req.origin_country)
            return []

    class FakeReg:
        cj = FakeCj()

    client.app.dependency_overrides[registry_dep] = lambda: FakeReg()
    try:
        url = "/api/v1/shipping/quote"
        body = {"listing_id": lst.id, "dest_country": "US", "dry_run": False}
        assert client.post(url, json=body, headers=ORIGIN).status_code == 200
        assert client.post(url, json={**body, "origin_country": "cn"}, headers=ORIGIN).status_code == 200
    finally:
        client.app.dependency_overrides.pop(registry_dep, None)
    assert seen == ["DE", "CN"]


def test_scenario_rejects_negative_costs(client):
    """Custo negativo (frete, produto, taxa fixa, CAC) viraria crédito e inflaria a margem: 422."""
    base = {"price_final": {"amount": "30", "currency": "USD"}, "product_cost": {"amount": "4", "currency": "USD"},
            "shipping_cost": {"amount": "4", "currency": "USD"}, "collected_tax_rate": "0", "gateway_pct": "0",
            "gateway_fixed": {"amount": "0", "currency": "USD"}, "fx_overrides": {"USD": "5.50"}}
    url = "/api/v1/scenarios/calculate"
    assert client.post(url, json=base, headers=ORIGIN).status_code == 200
    for field in ("product_cost", "shipping_cost", "gateway_fixed", "cac", "other_variable"):
        body = {**base, field: {"amount": "-1", "currency": "USD"}}
        assert client.post(url, json=body, headers=ORIGIN).status_code == 422, field


def test_scenario_ignores_fx_older_than_ttl(client, settings):
    """Sem override, o simulador não usa câmbio vencido (mesma regra de build_context)."""
    from datetime import date, timedelta

    from app.db.session import session_scope
    from tests.integration.helpers import commit

    old = (date.today() - timedelta(days=20)).isoformat()
    with session_scope(settings.active_db_path) as db:
        commit(db, "fx", f"base,quote,rate,rate_date,source,source_url\nUSD,BRL,5.50,{old},teste,\n")
    body = {"price_final": {"amount": "30", "currency": "USD"}, "product_cost": {"amount": "4", "currency": "USD"},
            "shipping_cost": {"amount": "4", "currency": "USD"}, "collected_tax_rate": "0", "gateway_pct": "0",
            "gateway_fixed": {"amount": "0", "currency": "USD"}}
    r = client.post("/api/v1/scenarios/calculate", json=body, headers=ORIGIN)
    assert r.status_code == 200 and "fx:USD->BRL" in r.json()["scenario"]["missing"]
    ok = client.post("/api/v1/scenarios/calculate", json={**body, "fx_overrides": {"USD": "5.50"}}, headers=ORIGIN)
    assert ok.status_code == 200 and "fx:USD->BRL" not in ok.json()["scenario"]["missing"]


def test_scenario_unsupported_currency_is_422_not_500(client):
    base = {"price_final": {"amount": "30", "currency": "USD"}, "product_cost": {"amount": "4", "currency": "USD"},
            "shipping_cost": {"amount": "4", "currency": "USD"}, "collected_tax_rate": "0", "gateway_pct": "0",
            "gateway_fixed": {"amount": "0", "currency": "USD"}, "fx_overrides": {"USD": "5.50"}}
    url = "/api/v1/scenarios/calculate"
    assert client.post(url, json={**base, "shipping_cost": {"amount": "4", "currency": "XYZ"}}, headers=ORIGIN).status_code == 422
    assert client.post(url, json={**base, "fx_overrides": {"XYZ": "1"}}, headers=ORIGIN).status_code == 422


def test_scenario_negative_cash_inputs_are_rejected(client):
    base = {"price_final": {"amount": "30", "currency": "USD"}, "product_cost": {"amount": "4", "currency": "USD"},
            "shipping_cost": {"amount": "4", "currency": "USD"}, "collected_tax_rate": "0", "gateway_pct": "0",
            "gateway_fixed": {"amount": "0", "currency": "USD"}, "fx_overrides": {"USD": "5.50"},
            "cash": {"capital_brl": "300", "orders_per_day": 1, "days": 10, "upfront_per_order_brl": "50",
                     "ad_spend_per_order_brl": "-20", "net_receipt_per_order_brl": "90", "payout_hold_days": 7}}
    r = client.post("/api/v1/scenarios/calculate", json=base, headers=ORIGIN)
    assert r.status_code == 422, r.text
