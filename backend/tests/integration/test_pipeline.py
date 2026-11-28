from decimal import Decimal

import httpx
import pytest
from sqlalchemy import select

from app.db.session import session_scope
from app.jobs import locks
from app.jobs.pipeline import RunParams, create_run, execute_run
from app.models import Evidence, FxRate, JobRun, Opportunity, Product, ShippingQuote
from app.providers.cj import CjProvider
from app.services.app_config import load_config, save_config
from app.services.registry import Registry
from tests.integration.helpers import seed_real_like


def run_once(settings, registry, **req):
    with session_scope(settings.active_db_path) as db:
        cfg = load_config(db)
        run = create_run(db, cfg, RunParams.from_request(cfg, {"countries": ["US", "GB"], "discover": False, **req}), "cli")
        db.commit()
        rid = run.id
    status = execute_run(rid, settings, registry)
    return rid, status


def test_empty_real_db_reports_pending_not_fake_results(settings):
    reg = Registry(settings, settings.active_db_path)
    rid, status = run_once(settings, reg)
    with session_scope(settings.active_db_path) as db:
        run = db.get(JobRun, rid)
        assert status == "partial"  # CJ desativado é fonte indisponível
        assert any("CJdropshipping" in s for s in run.unavailable_sources)
        assert db.scalar(select(Opportunity).where(Opportunity.run_id == rid)) is None
        assert any("importe um CSV" in t for t in run.pending_tasks)
    assert (settings.exports_dir / "real" / f"run-{rid}.md").exists()


def test_full_csv_flow_reaches_review_ready(settings, db):
    seed_real_like(db)
    cfg = load_config(db)
    save_config(db, cfg.model_copy(update={"fixed_costs_month_brl": Decimal(100), "category_risk": {"casa": "low"}}))
    db.commit()
    reg = Registry(settings, settings.active_db_path)
    rid, status = run_once(settings, reg)
    with session_scope(settings.active_db_path) as s:
        opps = {(s.get(Product, o.product_id).name, o.market): o for o in s.scalars(select(Opportunity).where(Opportunity.run_id == rid))}
        us = opps[("Test Organizer", "US")]
        assert us.status == "review_ready", us.status_reasons
        assert us.price_basis == "competitor_median" and us.suggested_price == Decimal("28.99")
        assert us.confidence >= 70 and us.score_adjusted is not None
        assert us.finance["scenarios"]["paid_base"] is None  # CAC desconhecido não é inventado
        # GB sem frete/demanda/tributo -> pendente, nunca aprovado
        assert opps[("Test Organizer", "GB")].status == "needs_evidence"
        assert opps[("Test Vitamin Gummies", "US")].status == "blocked"
        assert all(s.get(Evidence, e) is not None for e in us.evidence_ids)


def test_unknown_demand_is_never_review_ready(settings, db):
    seed_real_like(db, with_demand=False)
    db.commit()
    rid, _ = run_once(settings, Registry(settings, settings.active_db_path))
    with session_scope(settings.active_db_path) as s:
        statuses = {o.status for o in s.scalars(select(Opportunity).where(Opportunity.run_id == rid))}
        assert "review_ready" not in statuses


def test_missing_costs_needs_evidence(settings, db):
    seed_real_like(db, with_costs=False)
    db.commit()
    rid, _ = run_once(settings, Registry(settings, settings.active_db_path))
    with session_scope(settings.active_db_path) as s:
        o = s.scalar(select(Opportunity).where(Opportunity.run_id == rid, Opportunity.market == "US",
                                               Opportunity.status != "blocked"))
        assert o.status == "needs_evidence" and any("taxes" in r or "payment" in r for r in o.status_reasons)


def test_demo_evidence_in_real_db_is_blocked(settings, db):
    seed_real_like(db)
    for ev in db.scalars(select(Evidence)):
        ev.evidence_type = "demo"
    db.commit()
    rid, _ = run_once(settings, Registry(settings, settings.active_db_path))
    with session_scope(settings.active_db_path) as s:
        assert {o.status for o in s.scalars(select(Opportunity).where(Opportunity.run_id == rid))} == {"blocked"}


def test_lock_prevents_concurrent_run(settings):
    reg = Registry(settings, settings.active_db_path)
    with session_scope(settings.active_db_path) as db:
        assert locks.acquire(db, "research", "other-process")
    rid, status = run_once(settings, reg)
    assert status == "failed"
    with session_scope(settings.active_db_path) as db:
        assert "lock" in db.get(JobRun, rid).error
        locks.release(db, "research", "other-process")


def test_cancel_before_stage(settings, db, monkeypatch):
    seed_real_like(db)
    db.commit()
    reg = Registry(settings, settings.active_db_path)
    from app.jobs import pipeline

    orig = pipeline.RunContext.stage

    def cancel_on_analyze(self, name, **kw):
        if name == "analyze":
            self.run.cancel_requested = True
            self.db.commit()
        return orig(self, name, **kw)

    monkeypatch.setattr(pipeline.RunContext, "stage", cancel_on_analyze)
    rid, status = run_once(settings, reg)
    assert status == "canceled"


def test_run_params_validation(settings, db):
    cfg = load_config(db)
    with pytest.raises(ValueError):
        RunParams.from_request(cfg, {"countries": ["BR"]})
    with pytest.raises(ValueError):
        RunParams.from_request(cfg, {"max_products": 0})


def test_cj_mocked_end_to_end(settings, db, cj_mock):
    reg = Registry(settings, settings.active_db_path)
    reg.cj = CjProvider(api_key="TEST-KEY", enabled=True, transport=httpx.MockTransport(cj_mock),
                        points_spent_today=reg.cj_usage.spent_today, on_usage=reg.cj_usage, sleep=lambda s: None)
    db.commit()
    rid, status = run_once(settings, reg, discover=True, search_terms=["drawer organizer"], max_products=2, max_quoted=2)
    with session_scope(settings.active_db_path) as s:
        run = s.get(JobRun, rid)
        assert run.counters["discovered"] == 2
        assert run.counters["quotes_fetched"] >= 1
        q = s.scalar(select(ShippingQuote).where(ShippingQuote.dest_country == "US"))
        assert q is not None and q.origin_country == "CN"  # estoque US = 0 não vira origem
        names = {s.get(Product, o.product_id).name: o.status for o in s.scalars(select(Opportunity).where(Opportunity.run_id == rid))}
        assert names["Fixture Lithium Battery Pack"] == "blocked"
        ev = s.get(Evidence, q.evidence_id)
        assert ev.provider == "cj" and ev.evidence_type == "observed"
    paths = [p for _, p in cj_mock.calls]
    assert "/product/listV2" in paths and "/product/query" in paths and "/logistic/freightCalculate" in paths
    assert not any("order" in p or "pay" in p or "cart" in p for p in paths)


def test_second_run_compares_with_previous(settings, db):
    seed_real_like(db)
    db.commit()
    reg = Registry(settings, settings.active_db_path)
    run_once(settings, reg)
    rid2, _ = run_once(settings, reg)
    with session_scope(settings.active_db_path) as s:
        assert s.get(JobRun, rid2).progress["comparison"]["previous_run_id"] == rid2 - 1


def test_cj_quote_lands_on_analyzed_listing_and_includes_fees(settings, db, cj_mock):
    """Regressões: (1) a oportunidade usa a listing por variante que recebeu a cotação;
    (2) custo do frete = totalPostageFee (postagem + impostos/desembaraço), não só logisticPrice;
    (3) execução seguinte reaproveita variantes conhecidas sem gastar /product/query de novo."""
    freight = {"code": 200, "result": True, "message": "Success", "requestId": "fee", "success": True,
               "data": [{"logisticAging": "6-9", "logisticPrice": 3.75, "logisticName": "CJPacket Fee",
                         "taxesFee": 1.20, "clearanceOperationFee": 0.30, "totalPostageFee": 5.25}]}
    cj_mock.queue("/logistic/freightCalculate", *[httpx.Response(200, json=freight) for _ in range(20)])
    reg = Registry(settings, settings.active_db_path)
    reg.cj = CjProvider(api_key="TEST-KEY", enabled=True, transport=httpx.MockTransport(cj_mock),
                        points_spent_today=reg.cj_usage.spent_today, on_usage=reg.cj_usage, sleep=lambda s: None)
    db.commit()
    rid, _ = run_once(settings, reg, discover=True, search_terms=["drawer organizer"], max_products=2, max_quoted=2)
    with session_scope(settings.active_db_path) as s:
        quotes = list(s.scalars(select(ShippingQuote).where(ShippingQuote.method == "CJPacket Fee")))
        assert quotes and all(q.cost == Decimal("5.25") for q in quotes)
        quoted = {(q.listing_id, q.dest_country) for q in quotes}
        opps = {(o.listing_id, o.market) for o in s.scalars(select(Opportunity).where(Opportunity.run_id == rid))}
        assert quoted <= opps, "cotação paga precisa chegar à oportunidade analisada"
    queries_before = sum(1 for _, p in cj_mock.calls if p == "/product/query")
    rid2, _ = run_once(settings, reg, discover=False, max_quoted=20)
    assert sum(1 for _, p in cj_mock.calls if p == "/product/query") == queries_before
    with session_scope(settings.active_db_path) as s:
        keys = [(o.listing_id, o.market) for o in s.scalars(select(Opportunity).where(Opportunity.run_id == rid2))]
        assert keys and len(keys) == len(set(keys)), "listing base + variante não podem duplicar oportunidade"


def test_multi_unit_quote_is_not_used_as_per_order_shipping(settings, db):
    """Cotação de 5 unidades (ex.: pedida na tela de fornecedores) não pode virar frete de 1 pedido."""
    from datetime import timedelta

    from app.db.base import utcnow
    from app.models import SupplierListing

    seed_real_like(db)
    db.commit()
    rid, _ = run_once(settings, Registry(settings, settings.active_db_path))
    with session_scope(settings.active_db_path) as s:
        gb = s.scalar(select(Opportunity).where(Opportunity.run_id == rid, Opportunity.market == "GB"))
        assert gb.landed_cost_usd is None or "frete" in " ".join(gb.missing or [])
        lst = s.get(SupplierListing, gb.listing_id)
        ev = s.get(Evidence, s.scalar(select(Evidence.id).limit(1)))
        s.add(ShippingQuote(listing_id=lst.id, origin_country="CN", dest_country="GB", method="Bulk x5", quantity=5,
                            cost=Decimal("0.50"), currency="USD", days_min=5, days_max=8, evidence_id=ev.id,
                            collected_at=utcnow(), valid_until=utcnow() + timedelta(days=1)))
    rid2, _ = run_once(settings, Registry(settings, settings.active_db_path))
    with session_scope(settings.active_db_path) as s:
        gb2 = s.scalar(select(Opportunity).where(Opportunity.run_id == rid2, Opportunity.market == "GB",
                                                 Opportunity.listing_id == gb.listing_id))
        assert gb2.landed_cost_usd == gb.landed_cost_usd and gb2.status == gb.status
        assert gb2.delivery_days_max != 8


def test_suggested_price_ignores_stale_offers_and_grosses_up_tax_exclusive(settings, db):
    """Regressões: oferta vencida não entra na mediana; preço sem tributo vira bruto antes do cenário."""
    from datetime import date, timedelta

    from tests.integration.helpers import commit

    seed_real_like(db)
    old = (date.today() - timedelta(days=60)).isoformat()
    today = date.today().isoformat()
    commit(db, "competitors",
           "product_id,product_name,market,url,seller,price,currency,shipping_price,bundle_qty,includes_tax,observed_at\n"
           f",Test Organizer,US,https://example.com/old,Z,999.00,USD,0,1,true,{old}\n"
           f",Test Organizer,GB,https://example.com/gb,G,10.00,GBP,0,1,false,{today}\n")
    commit(db, "costs", "market,key,value,currency,source_url,verified_at,evidence_type,notes\n"
                        "GB,collected_tax_rate,0.20,,,,observed,teste\n")
    db.commit()
    rid, _ = run_once(settings, Registry(settings, settings.active_db_path))
    with session_scope(settings.active_db_path) as s:
        opps = {o.market: o for o in s.scalars(select(Opportunity).where(Opportunity.run_id == rid))
                if s.get(Product, o.product_id).name == "Test Organizer"}
        assert opps["US"].suggested_price == Decimal("28.99")  # 999 vencido fora da mediana
        assert any("vencidas" in m for m in opps["US"].missing)
        assert opps["GB"].suggested_price == Decimal("12.00") and opps["GB"].price_currency == "GBP"


def test_stale_fx_and_stale_demand_never_review_ready(settings, db):
    """Câmbio além de ttl.fx_hours vira câmbio ausente; demanda além de ttl.keywords_hours vira 'expired'."""
    from datetime import timedelta

    from app.db.base import utcnow
    from app.models import FxRate, MarketSignal

    seed_real_like(db)
    cfg = load_config(db)
    save_config(db, cfg.model_copy(update={"fixed_costs_month_brl": Decimal(100), "category_risk": {"casa": "low"}}))
    db.commit()
    rid, _ = run_once(settings, Registry(settings, settings.active_db_path))
    with session_scope(settings.active_db_path) as s:
        base = s.scalar(select(Opportunity).where(Opportunity.run_id == rid, Opportunity.market == "US",
                                                  Opportunity.status == "review_ready"))
        assert base is not None
        old = utcnow() - timedelta(hours=cfg.ttl.fx_hours + 1)
        for r in s.scalars(select(FxRate)):
            r.collected_at = old
    rid2, _ = run_once(settings, Registry(settings, settings.active_db_path))
    with session_scope(settings.active_db_path) as s:
        o = s.scalar(select(Opportunity).where(Opportunity.run_id == rid2, Opportunity.listing_id == base.listing_id,
                                               Opportunity.market == "US"))
        assert o.status == "needs_evidence" and any("capacidade" in r for r in o.status_reasons)
        for r in s.scalars(select(FxRate)):
            r.collected_at = utcnow()
        for k in s.scalars(select(MarketSignal)):  # relatório antigo importado "hoje": idade pelo period_end
            k.period_end = (utcnow() - timedelta(hours=cfg.ttl.keywords_hours + 48)).date()
    rid3, _ = run_once(settings, Registry(settings, settings.active_db_path))
    with session_scope(settings.active_db_path) as s:
        o = s.scalar(select(Opportunity).where(Opportunity.run_id == rid3, Opportunity.listing_id == base.listing_id,
                                               Opportunity.market == "US"))
        assert o.status == "needs_evidence" and any("demand: expired" in r for r in o.status_reasons)


def test_stock_uses_quoted_origin_and_source_time(settings, db):
    """Estoque por armazém: zero nos EUA não anula estoque na origem cotada (CN);
    estoque importado com data antiga na fonte fica 'expired' mesmo importado hoje."""
    from datetime import timedelta

    from app.db.base import utcnow
    from app.models import InventorySnapshot
    from app.services import catalog

    seed_real_like(db)
    cfg = load_config(db)
    save_config(db, cfg.model_copy(update={"fixed_costs_month_brl": Decimal(100), "category_risk": {"casa": "low"}}))
    db.commit()
    rid, _ = run_once(settings, Registry(settings, settings.active_db_path))
    with session_scope(settings.active_db_path) as s:
        us = s.scalar(select(Opportunity).where(Opportunity.run_id == rid, Opportunity.market == "US",
                                                Opportunity.status == "review_ready"))
        lst = s.get(__import__("app.models", fromlist=["SupplierListing"]).SupplierListing, us.listing_id)
        snap = s.scalar(select(InventorySnapshot).where(InventorySnapshot.listing_id == lst.id))
        catalog.add_inventory(s, lst, country_code="US", quantity=0, evidence=s.get(Evidence, snap.evidence_id),
                              collected_at=utcnow())
    rid2, _ = run_once(settings, Registry(settings, settings.active_db_path))
    with session_scope(settings.active_db_path) as s:
        o = s.scalar(select(Opportunity).where(Opportunity.run_id == rid2, Opportunity.listing_id == us.listing_id,
                                               Opportunity.market == "US"))
        assert o.status == "review_ready", o.status_reasons  # frete cotado de CN, onde há 500 unidades
        for sn in s.scalars(select(InventorySnapshot).where(InventorySnapshot.listing_id == us.listing_id)):
            sn.collected_at = utcnow() - timedelta(hours=cfg.ttl.inventory_hours + 1)
    rid3, _ = run_once(settings, Registry(settings, settings.active_db_path))
    with session_scope(settings.active_db_path) as s:
        o = s.scalar(select(Opportunity).where(Opportunity.run_id == rid3, Opportunity.listing_id == us.listing_id,
                                               Opportunity.market == "US"))
        assert o.status == "needs_evidence" and any("stock: expired" in r for r in o.status_reasons)


def test_imported_inventory_keeps_source_observation_time(db):
    from datetime import date, timedelta

    from app.models import InventorySnapshot
    from tests.integration.helpers import commit

    old = (date.today() - timedelta(days=10)).isoformat()
    commit(db, "products",
           "product_name,category,supplier,supplier_product_id,supplier_variant_id,variant_sku,variant_attributes,price,"
           "currency,origin_country,weight_g,stock_qty,stock_country,gtin,url,image_url,collected_at,evidence_type,source_url\n"
           f"Old Stock,casa,S,P1,V1,SKU-OLD,,2.00,USD,CN,100,50,CN,,https://example.com/p,,{old},observed,\n")
    snap = db.scalar(select(InventorySnapshot))
    assert snap.collected_at.date() == date.fromisoformat(old)


def test_product_cap_counts_only_listings_that_pass_cost_filter(settings, db):
    from tests.integration.helpers import commit

    seed_real_like(db)
    # produtos mais recentes, todos acima do teto de custo: não podem consumir a cota de max_products
    rows = "".join(f"Caro {i},casa,S,PX{i},VX{i},SKU-X{i},,999.00,USD,CN,100,5,CN,,https://example.com/x{i},,"
                   f"{__import__('datetime').date.today().isoformat()},observed,\n" for i in range(3))
    commit(db, "products",
           "product_name,category,supplier,supplier_product_id,supplier_variant_id,variant_sku,variant_attributes,price,"
           "currency,origin_country,weight_g,stock_qty,stock_country,gtin,url,image_url,collected_at,evidence_type,source_url\n"
           + rows)
    db.commit()
    rid, _ = run_once(settings, Registry(settings, settings.active_db_path), max_products=2)
    with session_scope(settings.active_db_path) as s:
        run = s.get(JobRun, rid)
        assert run.counters["candidates"] >= 2 and run.counters["prefiltered_out"] >= 3


def test_blank_fixed_gateway_fee_is_missing_not_zero(settings, db):
    """gateway_fee_pct informado mas gateway_fee_fixed vazio: nunca calcula como zero nem libera review_ready."""
    from app.models import CostAssumption

    seed_real_like(db)
    fixed = db.scalar(select(CostAssumption).where(CostAssumption.market == "*", CostAssumption.key == "gateway_fee_fixed"))
    fixed.value = None
    db.commit()
    rid, _ = run_once(settings, Registry(settings, settings.active_db_path))
    with session_scope(settings.active_db_path) as s:
        opps = list(s.scalars(select(Opportunity).where(Opportunity.run_id == rid, Opportunity.market == "US",
                                                        Opportunity.status != "blocked")))
        assert opps
        for o in opps:
            assert o.status == "needs_evidence"
            assert any("payment_fees" in r for r in o.status_reasons)


def _dead_pid() -> int:
    import subprocess
    import sys

    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def test_abandoned_run_is_recovered_before_new_work(settings, db):
    """Processo morto (stop.ps1/queda) deixa 'running' + lock: a próxima pesquisa não pode ficar bloqueada."""
    import socket
    from datetime import timedelta

    from app.db.base import utcnow
    from app.jobs.pipeline import LOCK_NAME
    from app.jobs.scheduler import run_scheduled

    seed_real_like(db)
    stuck = JobRun(kind="research", trigger="manual", status="running", params={}, started_at=utcnow())
    old_queued = JobRun(kind="research", trigger="manual", status="queued", params={},
                        created_at=utcnow() - timedelta(hours=1))
    db.add_all([stuck, old_queued])
    db.commit()
    assert locks.acquire(db, LOCK_NAME, f"{socket.gethostname()}:{_dead_pid()}:run{stuck.id}")
    status = run_scheduled(settings, "manual")
    assert status in ("completed", "partial")
    with session_scope(settings.active_db_path) as s:
        for rid in (stuck.id, old_queued.id):
            r = s.get(JobRun, rid)
            assert r.status == "failed" and "processo terminou" in r.error and r.finished_at is not None
        assert locks.holder(s, LOCK_NAME) is None


def test_live_or_fresh_runs_are_not_recovered(settings, db):
    import socket

    from app.jobs.pipeline import LOCK_NAME, recover_abandoned_runs

    live = JobRun(kind="research", trigger="manual", status="running", params={})
    fresh = JobRun(kind="research", trigger="manual", status="queued", params={})
    db.add_all([live, fresh])
    db.commit()
    assert locks.acquire(db, LOCK_NAME, f"{locks.owner_id()}:run{live.id}")  # este processo: vivo
    assert recover_abandoned_runs(db) == []
    assert db.get(JobRun, live.id).status == "running" and db.get(JobRun, fresh.id).status == "queued"
    assert locks.owner_alive(f"{socket.gethostname()}:{_dead_pid()}:run1") is False
    assert locks.owner_alive("outro-host:123:run1") is None
    locks.release(db, LOCK_NAME, f"{locks.owner_id()}:run{live.id}")


def test_lock_is_renewed_while_run_is_active(settings, db, monkeypatch):
    """Execução mais longa que o prazo do lock: cada commit renova, então outro processo não sobrepõe."""
    from datetime import timedelta
    from functools import partial

    from app.db.base import utcnow
    from app.jobs import pipeline
    from app.models import AppLock

    seed_real_like(db)
    db.commit()
    monkeypatch.setattr(pipeline.locks, "acquire", partial(locks.acquire, ttl=timedelta(seconds=1)))
    seen: dict = {}
    real = pipeline._pipeline

    def spy(ctx, *a):
        real(ctx, *a)
        seen["expires_at"] = ctx.db.get(AppLock, pipeline.LOCK_NAME).expires_at

    monkeypatch.setattr(pipeline, "_pipeline", spy)
    _, status = run_once(settings, Registry(settings, settings.active_db_path))
    assert status in ("completed", "partial")
    assert seen["expires_at"] > utcnow() + timedelta(hours=1)


def test_creative_ignores_ads_from_other_markets(settings, db):
    """Anúncios só de GB não dão cobertura de criativo para US."""
    from tests.integration.helpers import commit

    seed_real_like(db)
    commit(db, "ads", "product_name,platform,ad_id,url,market,advertiser,first_seen,last_seen,status,notes\n"
                      "Test Organizer,meta,A1,https://example.com/ad1,GB,X,,,active,\n"
                      "Test Organizer,meta,A2,https://example.com/ad2,GB,X,,,active,\n")
    db.commit()
    rid, _ = run_once(settings, Registry(settings, settings.active_db_path))
    with session_scope(settings.active_db_path) as s:
        by_market = {o.market: o.breakdown["dimensions"]["creative"] for o in s.scalars(
            select(Opportunity).where(Opportunity.run_id == rid, Opportunity.status != "blocked"))}
    assert by_market["US"]["score"] is None and "outros mercados" in by_market["US"]["explanation"]
    assert by_market["GB"]["score"] is not None


def test_cost_ceiling_and_quote_order_use_usd_equivalent(settings, db):
    """Teto de custo e ordem de cotação comparam em USD: JPY barato não fica atrás de USD caro,
    e um custo acima do teto em outra moeda é filtrado."""
    from tests.integration.helpers import commit

    seed_real_like(db)
    commit(db, "fx", "base,quote,rate,rate_date,source,source_url\n"
                     f"JPY,BRL,0.035,{__import__('datetime').date.today().isoformat()},teste,\n")
    today = __import__("datetime").date.today().isoformat()
    commit(db, "products",
           "product_name,category,supplier,supplier_product_id,supplier_variant_id,variant_sku,variant_attributes,price,"
           "currency,origin_country,weight_g,stock_qty,stock_country,gtin,url,image_url,collected_at,evidence_type,source_url\n"
           f"Barato JPY,casa,JpSup,J1,JV1,JSKU1,,300,JPY,JP,100,100,JP,,https://example.com/j1,,{today},observed,\n"
           f"Caro JPY,casa,JpSup,J2,JV2,JSKU2,,999999,JPY,JP,100,100,JP,,https://example.com/j2,,{today},observed,\n")
    db.commit()
    rid, _ = run_once(settings, Registry(settings, settings.active_db_path), max_quoted=50)
    with session_scope(settings.active_db_path) as s:
        names = {s.get(Product, o.product_id).name for o in s.scalars(select(Opportunity).where(Opportunity.run_id == rid))}
        assert "Caro JPY" not in names  # ~US$ 6.364 > teto
        assert "Barato JPY" in names


def test_competitor_with_unknown_tax_status_is_left_out_of_price(settings, db):
    """Oferta legada sem includes_tax não entra na mediana como se já tivesse tributo."""
    from app.models import CompetitorOffer

    seed_real_like(db)
    for o in db.scalars(select(CompetitorOffer).where(CompetitorOffer.market == "US")):
        o.includes_tax = None
    db.commit()
    rid, _ = run_once(settings, Registry(settings, settings.active_db_path))
    with session_scope(settings.active_db_path) as s:
        us = s.scalar(select(Opportunity).where(Opportunity.run_id == rid, Opportunity.market == "US"))
        assert us.price_basis == "markup_assumed"  # sem mediana de concorrentes: hipótese explícita
        assert any("includes_tax não informado" in m for m in us.missing)


def test_fx_refresh_uses_source_date_not_import_time(settings, db):
    """Taxa antiga importada hoje não pode bloquear a busca no BCB."""
    from datetime import date, timedelta

    from tests.integration.helpers import commit

    seed_real_like(db)
    old = (date.today() - timedelta(days=20)).isoformat()
    db.execute(FxRate.__table__.delete())
    commit(db, "fx", f"base,quote,rate,rate_date,source,source_url\nUSD,BRL,5.50,{old},teste,\n")
    db.commit()

    calls: list[str] = []

    class FakeFx:
        enabled = True

        def fetch_latest(self, cur, day):
            calls.append(cur)
            return None

        def health(self):
            return {}

    reg = Registry(settings, settings.active_db_path)
    reg.fx = FakeFx()
    run_once(settings, reg)
    assert "USD" in calls


def test_competitor_with_unknown_shipping_is_left_out_of_price(settings, db):
    """Frete de concorrente em branco (dado legado) não vira frete grátis na mediana."""
    from app.models import CompetitorOffer

    seed_real_like(db)
    for o in db.scalars(select(CompetitorOffer).where(CompetitorOffer.market == "US")):
        o.shipping_price = None
    db.commit()
    rid, _ = run_once(settings, Registry(settings, settings.active_db_path))
    with session_scope(settings.active_db_path) as s:
        us = s.scalar(select(Opportunity).where(Opportunity.run_id == rid, Opportunity.market == "US"))
        assert us.price_basis == "markup_assumed"
        assert any("frete do concorrente não informado" in m for m in us.missing)


def test_quote_priority_counts_only_demand_in_requested_markets(db):
    """Sinal de demanda em mercado fora da execução não dá prioridade de cotação."""
    from app.jobs.pipeline import demand_markets

    seed_real_like(db)  # sinais de demanda em US
    pid = db.scalar(select(Product.id).where(Product.name == "Test Organizer"))
    assert demand_markets(db, [pid], ["US", "GB"]) == {pid: {"US"}}
    assert demand_markets(db, [pid], ["DE", "FR"]) == {}


def test_demand_top_term_is_chosen_among_fresh_reports(settings, db):
    """Relatório KP antigo com volume maior não esconde o relatório vigente de volume menor."""
    from datetime import date, timedelta

    from tests.integration.helpers import commit

    seed_real_like(db)  # termo vigente: 20000 buscas, period_end = hoje
    old_end = (date.today() - timedelta(days=200)).isoformat()
    old_start = (date.today() - timedelta(days=565)).isoformat()
    commit(db, "keywords",
           "product_id,product_name,market,term,language,avg_monthly_searches,competition,bid_low,bid_high,currency,"
           "period_start,period_end,match_type,source_url\n"
           f",Test Organizer,US,drawer organizer,en,90000,high,0.4,1.5,USD,{old_start},{old_end},broad,\n")
    db.commit()
    rid, _ = run_once(settings, Registry(settings, settings.active_db_path))
    with session_scope(settings.active_db_path) as s:
        us = s.scalar(select(Opportunity).where(Opportunity.run_id == rid, Opportunity.market == "US"))
        assert not any("vencida" in m and "Keyword Planner" in m for m in us.missing), us.missing
        assert us.breakdown["dimensions"]["demand"]["inputs"]["value"] == "20000"
