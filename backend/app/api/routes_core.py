"""Rotas: health, providers, dashboard, products, opportunities, evidence, markets, suppliers."""

from __future__ import annotations

import statistics
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import __version__
from app.api import serializers as ser
from app.api.common import Page, get_db, ok, registry_dep
from app.core.config import Settings, get_settings
from app.core.errors import Conflict, NotFound
from app.models import (
    AdObservation,
    AuditEvent,
    CompetitorOffer,
    CostAssumption,
    Evidence,
    FxRate,
    InventorySnapshot,
    JobRun,
    Keyword,
    Market,
    MarketSignal,
    Opportunity,
    OpportunityReview,
    PriceSnapshot,
    Product,
    ShippingQuote,
    Supplier,
    SupplierListing,
    TrendPoint,
    Variant,
    WatchlistItem,
)
from app.services.analysis import load_fx
from app.services.app_config import load_config
from app.services.finance import FxMissing, FxTable
from app.services.registry import Registry

router = APIRouter(prefix="/api/v1")

FINISHED = ("completed", "partial", "canceled")


def latest_run_id(db: Session) -> int | None:
    """Última execução finalizada que produziu oportunidades.

    Uma execução cancelada/vazia não deve esconder o ranking anterior da UI.
    """
    has_opps = select(Opportunity.id).where(Opportunity.run_id == JobRun.id).exists()
    return db.scalar(select(JobRun.id).where(JobRun.status.in_(FINISHED), has_opps).order_by(JobRun.id.desc()).limit(1))


@router.get("/health")
def health(settings: Settings = Depends(get_settings), db: Session = Depends(get_db)):
    db.execute(select(1))
    return ok({"status": "ok", "version": __version__, "mode": "demo" if settings.demo_mode else "real",
               "env": settings.app_env, "timezone": settings.tz, "paid_apis_allowed": settings.allow_paid_apis,
               "ai_provider": settings.ai_provider})


@router.get("/providers")
def providers(reg: Registry = Depends(registry_dep)):
    return ok({"items": reg.health()})


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
              reg: Registry = Depends(registry_dep)):
    cfg = load_config(db)
    rid = latest_run_id(db)
    run = db.get(JobRun, rid) if rid else None
    running = db.scalar(select(JobRun).where(JobRun.status.in_(("queued", "running"))).order_by(JobRun.id.desc()).limit(1))
    by_status: dict[str, int] = {}
    if rid:
        for st, n in db.execute(select(Opportunity.status, func.count()).where(Opportunity.run_id == rid)
                                .group_by(Opportunity.status)):
            by_status[st] = n
    alerts: list[dict] = []
    missing_assumptions = [a.key for a in db.scalars(select(CostAssumption).where(
        CostAssumption.market == "*", CostAssumption.value.is_(None),
        CostAssumption.key.in_(("gateway_fee_pct", "gateway_fee_fixed"))))]
    if missing_assumptions:
        alerts.append({"level": "warning", "message": "Taxa do gateway não informada (" + ", ".join(sorted(missing_assumptions))
                       + "): oportunidades ficam em 'needs_evidence' até configurar (Configurações > Custos)."})
    taxes_set = db.scalar(select(func.count()).select_from(CostAssumption).where(
        CostAssumption.key == "collected_tax_rate", CostAssumption.value.is_not(None))) or 0
    if taxes_set == 0:
        alerts.append({"level": "warning", "message": "Nenhum tributo por mercado informado (collected_tax_rate)."})
    if not db.scalar(select(func.count()).select_from(FxRate)):
        alerts.append({"level": "warning", "message": "Sem taxas de câmbio: rode uma pesquisa (BCB PTAX) ou importe CSV."})
    provs = reg.health()
    return ok({
        "mode": "demo" if settings.demo_mode else "real",
        "latest_run": ser.run(run) if run else None,
        "active_run": ser.run(running) if running else None,
        "opportunities_by_status": by_status,
        "totals": {
            "products": db.scalar(select(func.count()).select_from(Product)) or 0,
            "listings": db.scalar(select(func.count()).select_from(SupplierListing)) or 0,
            "shipping_quotes": db.scalar(select(func.count()).select_from(ShippingQuote)) or 0,
            "demand_signals": db.scalar(select(func.count()).select_from(MarketSignal)) or 0,
            "watchlist": db.scalar(select(func.count()).select_from(WatchlistItem)) or 0,
        },
        "capital": {"budget_brl": cfg.budget_brl, "reserve_brl": cfg.reserve_brl,
                    "available_brl": cfg.available_capital_brl},
        "providers": [{"name": p["name"], "state": p["state"], "live_validated": p["live_validated"]} for p in provs],
        "alerts": alerts,
    })


# ------------------------------------------------------------------ opportunities

SORTABLE = {"score_adjusted": Opportunity.score_adjusted, "confidence": Opportunity.confidence,
            "margin": Opportunity.margin_pre_ads, "contribution": Opportunity.contribution_pre_ads,
            "cost": Opportunity.landed_cost_usd, "delivery": Opportunity.delivery_days_max,
            "price": Opportunity.suggested_price, "created_at": Opportunity.created_at}


@router.get("/opportunities")
def list_opportunities(
    page: Page = Depends(), db: Session = Depends(get_db),
    run_id: int | None = None, market: str | None = Query(None, max_length=2),
    status: str | None = None, category: str | None = None, q: str | None = Query(None, max_length=100),
    min_margin: Decimal | None = None, max_delivery: int | None = None, max_cost_usd: Decimal | None = None,
    supplier: str | None = None, product_id: int | None = None,
    sort: str = "score_adjusted", order: Literal["asc", "desc"] = "desc",
):
    rid = run_id or latest_run_id(db)
    if rid is None:
        return ok({**page.wrap([], 0), "run_id": None})
    stmt = (select(Opportunity, Product, SupplierListing).join(Product, Product.id == Opportunity.product_id)
            .join(SupplierListing, SupplierListing.id == Opportunity.listing_id)
            .join(Supplier, Supplier.id == SupplierListing.supplier_id).where(Opportunity.run_id == rid))
    if market:
        stmt = stmt.where(Opportunity.market == market.upper())
    if status:
        stmt = stmt.where(Opportunity.status.in_(status.split(",")))
    if category:
        stmt = stmt.where(Product.category == category)
    if q:
        stmt = stmt.where(or_(Product.name.ilike(f"%{q}%"), Product.normalized_name.ilike(f"%{q.lower()}%")))
    if product_id:
        stmt = stmt.where(Opportunity.product_id == product_id)
    if supplier:
        stmt = stmt.where(Supplier.name == supplier)
    rows = list(db.execute(stmt))
    # filtros numéricos em Python: colunas Decimal são TEXT no SQLite (comparação textual seria errada)
    if min_margin is not None:
        rows = [r for r in rows if r[0].margin_pre_ads is not None and r[0].margin_pre_ads >= min_margin]
    if max_delivery is not None:
        rows = [r for r in rows if r[0].delivery_days_max is not None and r[0].delivery_days_max <= max_delivery]
    if max_cost_usd is not None:
        rows = [r for r in rows if r[0].landed_cost_usd is not None and r[0].landed_cost_usd <= max_cost_usd]
    key = SORTABLE.get(sort, Opportunity.score_adjusted).key
    present = [r for r in rows if getattr(r[0], key) is not None]
    absent = [r for r in rows if getattr(r[0], key) is None]
    present.sort(key=lambda r: (getattr(r[0], key), -(r[0].cash_upfront_brl or 0)), reverse=(order == "desc"))
    rows = present + absent  # nulos sempre no fim
    total = len(rows)
    items = [ser.opportunity(o, p, lst) for o, p, lst in rows[page.offset: page.offset + page.page_size]]
    return ok({**page.wrap(items, total), "run_id": rid})


@router.get("/opportunities/{opp_id}")
def get_opportunity(opp_id: int, db: Session = Depends(get_db)):
    o = db.get(Opportunity, opp_id)
    if o is None:
        raise NotFound("oportunidade não encontrada")
    p = db.get(Product, o.product_id)
    lst = db.get(SupplierListing, o.listing_id)
    evs = [ser.evidence(e) for e in db.scalars(select(Evidence).where(Evidence.id.in_(o.evidence_ids or [])))]
    reviews = [{"id": r.id, "decision": r.decision, "note": r.note, "author": r.author, "created_at": r.created_at}
               for r in db.scalars(select(OpportunityReview).where(OpportunityReview.opportunity_id == o.id)
                                   .order_by(OpportunityReview.id.desc()))]
    market = db.get(Market, o.market)
    return ok({**ser.opportunity(o, p, lst, full=True), "evidence": evs, "reviews": reviews,
               "regulatory_checklist": (market.regulatory_profile or {}).get("checklist", []) if market else []})


class ReviewIn(BaseModel):
    decision: Literal["approved_for_test", "rejected", "needs_more_evidence"]
    note: str | None = Field(None, max_length=2000)
    author: str = Field("operador", min_length=1, max_length=80)


@router.post("/opportunities/{opp_id}/review")
def review_opportunity(opp_id: int, body: ReviewIn, db: Session = Depends(get_db)):
    o = db.get(Opportunity, opp_id)
    if o is None:
        raise NotFound("oportunidade não encontrada")
    if body.decision == "approved_for_test" and o.status != "review_ready":
        raise Conflict(f"só é possível aprovar oportunidades 'review_ready' (atual: {o.status})")
    db.add(OpportunityReview(opportunity_id=o.id, decision=body.decision, note=body.note, author=body.author))
    if body.decision == "approved_for_test":
        o.status = "approved_for_test"
        o.status_reasons = [*o.status_reasons, f"aprovado para teste por {body.author} (não dispara compra/publicação)"]
    db.add(AuditEvent(actor=body.author, action=f"review.{body.decision}", target=f"opportunity:{o.id}",
                      details={"note": body.note}))
    db.flush()
    return ok({"id": o.id, "status": o.status})


@router.get("/evidence/{ev_id}")
def get_evidence(ev_id: int, db: Session = Depends(get_db)):
    e = db.get(Evidence, ev_id)
    if e is None:
        raise NotFound("evidência não encontrada")
    return ok(ser.evidence(e))


# ------------------------------------------------------------------ products


@router.get("/products")
def list_products(page: Page = Depends(), db: Session = Depends(get_db), q: str | None = Query(None, max_length=100),
                  category: str | None = None):
    stmt = select(Product)
    if q:
        stmt = stmt.where(Product.name.ilike(f"%{q}%"))
    if category:
        stmt = stmt.where(Product.category == category)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = []
    for p in db.scalars(stmt.order_by(Product.id.desc()).offset(page.offset).limit(page.page_size)):
        items.append({"id": p.id, "name": p.name, "category": p.category, "image_url": p.image_url,
                      "variants": len(p.variants), "status": p.status, "created_at": p.created_at})
    return ok(page.wrap(items, total))


@router.get("/categories")
def categories(db: Session = Depends(get_db)):
    rows = db.execute(select(Product.category, func.count()).where(Product.category.is_not(None))
                      .group_by(Product.category).order_by(Product.category))
    return ok({"items": [{"category": c, "products": n} for c, n in rows]})


@router.get("/products/{product_id}")
def get_product(product_id: int, db: Session = Depends(get_db)):
    p = db.get(Product, product_id)
    if p is None:
        raise NotFound("produto não encontrado")
    listings = list(db.scalars(select(SupplierListing).join(Variant).where(Variant.product_id == p.id)))
    lids = [lst.id for lst in listings]
    rid = latest_run_id(db)
    opps = []
    if rid:
        opps = [ser.opportunity(o, None, db.get(SupplierListing, o.listing_id)) for o in db.scalars(
            select(Opportunity).where(Opportunity.run_id == rid, Opportunity.product_id == p.id))]
    price_hist = [{"listing_id": s.listing_id, "price": s.price, "currency": s.currency, "collected_at": s.collected_at,
                   "evidence_id": s.evidence_id} for s in db.scalars(
        select(PriceSnapshot).where(PriceSnapshot.listing_id.in_(lids)).order_by(PriceSnapshot.collected_at))]
    inv_hist = [{"listing_id": s.listing_id, "country_code": s.country_code, "quantity": s.quantity,
                 "collected_at": s.collected_at, "evidence_id": s.evidence_id} for s in db.scalars(
        select(InventorySnapshot).where(InventorySnapshot.listing_id.in_(lids)).order_by(InventorySnapshot.collected_at))]
    quotes = [ser.quote(q) for q in db.scalars(select(ShippingQuote).where(ShippingQuote.listing_id.in_(lids))
                                               .order_by(ShippingQuote.collected_at.desc()).limit(200))]
    signals = [{"id": s.id, "market": s.market, "term": s.term, "metric": s.metric, "value": s.value, "unit": s.unit,
                "source": s.source, "methodology": s.methodology, "period_start": s.period_start,
                "period_end": s.period_end, "extra": s.extra, "evidence_id": s.evidence_id}
               for s in db.scalars(select(MarketSignal).where(MarketSignal.product_id == p.id))]
    trends: dict[str, list] = {}
    for tp in db.scalars(select(TrendPoint).where(TrendPoint.product_id == p.id).order_by(TrendPoint.point_date)):
        trends.setdefault(f"{tp.market}|{tp.term}|{tp.query_id}", []).append(
            {"date": tp.point_date, "value": tp.value, "below_one": tp.below_one})
    watch = db.scalar(select(WatchlistItem).where(WatchlistItem.product_id == p.id).limit(1))
    return ok({
        "id": p.id, "name": p.name, "category": p.category, "description": p.description, "image_url": p.image_url,
        "image_source": p.image_source, "gtin": p.gtin, "status": p.status,
        "keywords": [{"term": k.term, "language": k.language} for k in db.scalars(select(Keyword).where(Keyword.product_id == p.id))],
        "variants": [{"id": v.id, "sku": v.sku, "name": v.name, "attributes": v.attributes, "weight_g": v.weight_g}
                     for v in p.variants],
        "listings": [{"id": lst.id, "variant_id": lst.variant_id, "variant_sku": lst.variant.sku,
                      "supplier": lst.supplier.name, "provider": lst.provider, "external_id": lst.external_id,
                      "external_variant_id": lst.external_variant_id, "url": lst.url, "price": lst.price,
                      "currency": lst.currency, "origin_country": lst.origin_country,
                      "price_evidence_id": lst.price_evidence_id, "updated_at": lst.updated_at} for lst in listings],
        "price_history": price_hist, "inventory_history": inv_hist, "shipping_quotes": quotes,
        "competitors": [ser.competitor(c) for c in db.scalars(select(CompetitorOffer).where(CompetitorOffer.product_id == p.id))],
        "ads": [ser.ad(a) for a in db.scalars(select(AdObservation).where(AdObservation.product_id == p.id))],
        "signals": signals, "trends": [{"key": k, "points": v} for k, v in trends.items()],
        "opportunities": opps, "run_id": rid, "watchlist_item_id": watch.id if watch else None,
    })


# ------------------------------------------------------------------ markets / suppliers


def _median_in(fx: FxTable, values: list[tuple[Decimal, str]], target: str) -> tuple[Decimal | None, int]:
    """Mediana convertida para `target`. Valores sem câmbio disponível são excluídos (e contados)."""
    converted: list[Decimal] = []
    skipped = 0
    for amount, cur in values:
        if cur == target:
            converted.append(amount)
            continue
        try:
            converted.append(amount * fx.rate(cur, target))
        except FxMissing:
            skipped += 1
    return (statistics.median(converted) if converted else None), skipped


@router.get("/markets")
def markets(db: Session = Depends(get_db), run_id: int | None = None):
    rid = run_id or latest_run_id(db)
    opps_by_m: dict[str, list[Opportunity]] = {}
    if rid:
        for o in db.scalars(select(Opportunity).where(Opportunity.run_id == rid)):
            opps_by_m.setdefault(o.market, []).append(o)
    taxes = {a.market: a for a in db.scalars(select(CostAssumption).where(CostAssumption.key == "collected_tax_rate"))}
    demand = dict(db.execute(select(MarketSignal.market, func.count(func.distinct(MarketSignal.product_id)))
                             .group_by(MarketSignal.market)).all())
    fx, _ = load_fx(db, max_age_hours=load_config(db).ttl.fx_hours)
    comp: dict[str, list[tuple[Decimal, str]]] = {}
    for c in db.scalars(select(CompetitorOffer)):
        comp.setdefault(c.market, []).append((c.price, c.currency))
    quotes: dict[str, list[ShippingQuote]] = {}
    for q in db.scalars(select(ShippingQuote)):
        quotes.setdefault(q.dest_country, []).append(q)
    items = []
    for m in db.scalars(select(Market).order_by(Market.code)):
        os_ = opps_by_m.get(m.code, [])
        margins = [o.margin_pre_ads for o in os_ if o.margin_pre_ads is not None]
        confs = [o.confidence for o in os_]
        checklist = (m.regulatory_profile or {}).get("checklist", [])
        qs = quotes.get(m.code, [])
        ship_median, ship_skipped = _median_in(fx, [(q.cost, q.currency) for q in qs if q.cost is not None], "USD")
        comp_median, comp_skipped = _median_in(fx, comp.get(m.code, []), m.currency)
        tax = taxes.get(m.code)
        items.append({
            "code": m.code, "name": m.name, "languages": m.languages, "currency": m.currency, "region": m.region,
            "enabled": m.enabled, "representative_postcodes": m.representative_postcodes,
            "products_with_demand_signal": demand.get(m.code, 0),
            "opportunities_evaluated": len(os_),
            "review_ready": sum(1 for o in os_ if o.status in ("review_ready", "approved_for_test")),
            "median_margin_pre_ads": statistics.median(margins) if margins else None,
            "mean_confidence": (sum(confs) / len(confs)) if confs else None,
            "competitor_offers": len(comp.get(m.code, [])),
            "median_competitor_price": comp_median, "median_competitor_price_currency": m.currency,
            "competitor_offers_without_fx": comp_skipped,
            "shipping_quotes": len(qs), "median_shipping_usd": ship_median, "shipping_quotes_without_fx": ship_skipped,
            "collected_tax_rate": tax.value if tax else None,
            "tax_source": tax.source_url if tax else None,
            "regulatory_checked": sum(1 for c in checklist if c.get("verified")), "regulatory_total": len(checklist),
        })
    return ok({"items": items, "run_id": rid,
               "note": "Demanda = nº de produtos com sinal importado; não é participação de vendas."})


@router.get("/suppliers")
def suppliers(db: Session = Depends(get_db)):
    items = []
    for s in db.scalars(select(Supplier).order_by(Supplier.name)):
        lsts = list(db.scalars(select(SupplierListing).where(SupplierListing.supplier_id == s.id)))
        lids = [x.id for x in lsts]
        last_q = db.scalar(select(func.max(ShippingQuote.collected_at)).where(ShippingQuote.listing_id.in_(lids))) if lids else None
        origins = sorted({x.origin_country for x in lsts if x.origin_country})
        stock_countries = sorted({c for (c,) in db.execute(select(InventorySnapshot.country_code).where(
            InventorySnapshot.listing_id.in_(lids), InventorySnapshot.country_code.is_not(None)).distinct())}) if lids else []
        items.append({"id": s.id, "name": s.name, "provider": s.provider, "url": s.url, "listings": len(lsts),
                      "origin_countries": origins, "stock_countries": stock_countries, "last_quote_at": last_q})
    return ok({"items": items})


@router.get("/suppliers/{supplier_id}/listings")
def supplier_listings(supplier_id: int, page: Page = Depends(), db: Session = Depends(get_db)):
    s = db.get(Supplier, supplier_id)
    if s is None:
        raise NotFound("fornecedor não encontrado")
    stmt = select(SupplierListing).where(SupplierListing.supplier_id == s.id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = []
    for lst in db.scalars(stmt.order_by(SupplierListing.id).offset(page.offset).limit(page.page_size)):
        inv = db.scalar(select(InventorySnapshot).where(InventorySnapshot.listing_id == lst.id)
                        .order_by(InventorySnapshot.collected_at.desc()).limit(1))
        qs = [ser.quote(q) for q in db.scalars(select(ShippingQuote).where(ShippingQuote.listing_id == lst.id)
                                               .order_by(ShippingQuote.collected_at.desc()).limit(10))]
        items.append({"id": lst.id, "product_id": lst.variant.product_id, "product": lst.variant.product.name,
                      "variant_sku": lst.variant.sku, "external_id": lst.external_id,
                      "external_variant_id": lst.external_variant_id, "url": lst.url, "price": lst.price,
                      "currency": lst.currency, "origin_country": lst.origin_country,
                      "stock": {"quantity": inv.quantity, "country_code": inv.country_code,
                                "collected_at": inv.collected_at} if inv else None,
                      "quotes": qs, "updated_at": lst.updated_at})
    return ok(page.wrap(items, total))
