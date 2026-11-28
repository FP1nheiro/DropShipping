"""Rotas: runs, reports, imports, settings, scenarios, shipping, watchlist."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api import serializers as ser
from app.api.common import Page, get_db, ok, registry_dep
from app.core.config import Settings, get_settings
from app.core.errors import AppError, Conflict, NotFound, ValidationFailed
from app.core.money import Money, MoneyError, check_currency
from app.db.base import utcnow
from app.jobs import executor
from app.jobs.pipeline import RunParams, create_run, recover_abandoned_runs
from app.models import (
    AuditEvent,
    CostAssumption,
    FxRate,
    JobRun,
    JobRunLog,
    Market,
    Product,
    ProviderUsage,
    ShippingQuote,
    SupplierListing,
    WatchlistEvent,
    WatchlistItem,
)
from app.providers.base import ProviderUnavailable, ShippingRequest
from app.reports.builder import build_csv, build_markdown
from app.services import catalog, imports
from app.services.analysis import load_fx
from app.services.app_config import AppConfig, load_config, save_config
from app.services.finance import (
    CashFlowInput,
    Fee,
    FxQuote,
    ScenarioInput,
    calculate_scenario,
    project_cash,
    simultaneous_capacity,
)
from app.services.markets import GLOBAL_ASSUMPTIONS, MARKET_ASSUMPTIONS
from app.services.registry import Registry

router = APIRouter(prefix="/api/v1")


# ------------------------------------------------------------------ runs

class RunIn(BaseModel):
    countries: list[str] | None = Field(None, max_length=15)
    max_products: int | None = Field(None, ge=1, le=500)
    max_quoted: int | None = Field(None, ge=0, le=50)
    max_markets: int | None = Field(None, ge=1, le=15)
    search_terms: list[str] | None = Field(None, max_length=50)
    discover: bool = True


@router.post("/runs", status_code=202)
def create_run_route(body: RunIn, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    recover_abandoned_runs(db)
    active = db.scalar(select(JobRun).where(JobRun.status.in_(("queued", "running"))).limit(1))
    if active:
        raise Conflict(f"já existe execução ativa (#{active.id})", details={"run_id": active.id})
    cfg = load_config(db)
    try:
        params = RunParams.from_request(cfg, body.model_dump(exclude_none=True))
    except ValueError as exc:
        raise ValidationFailed(str(exc)) from exc
    run = create_run(db, cfg, params, "manual")
    db.add(AuditEvent(actor="operator", action="run.create", target=f"run:{run.id}", details=params.to_dict()))
    db.commit()
    executor.submit(run.id, settings)
    return ok(ser.run(run), 202)


@router.get("/runs")
def list_runs(page: Page = Depends(), db: Session = Depends(get_db)):
    total = db.scalar(select(func.count()).select_from(JobRun)) or 0
    items = [ser.run(r) for r in db.scalars(select(JobRun).order_by(JobRun.id.desc())
                                            .offset(page.offset).limit(page.page_size))]
    return ok(page.wrap(items, total))


@router.get("/runs/{run_id}")
def get_run(run_id: int, db: Session = Depends(get_db)):
    r = db.get(JobRun, run_id)
    if r is None:
        raise NotFound("execução não encontrada")
    logs = [{"ts": lg.ts, "level": lg.level, "stage": lg.stage, "message": lg.message} for lg in db.scalars(
        select(JobRunLog).where(JobRunLog.run_id == r.id).order_by(JobRunLog.id.desc()).limit(200))]
    usage = [{"provider": p, "operation": o, "calls": n, "points": pts, "failures": f}
             for p, o, n, pts, f in db.execute(
                 select(ProviderUsage.provider, ProviderUsage.operation, func.count(), func.sum(ProviderUsage.points),
                        func.sum(func.iif(ProviderUsage.ok, 0, 1)))
                 .where(ProviderUsage.run_id == r.id).group_by(ProviderUsage.provider, ProviderUsage.operation))]
    return ok({**ser.run(r), "logs": logs, "usage": usage, "pending_tasks": r.pending_tasks or []})


@router.post("/runs/{run_id}/cancel")
def cancel_run(run_id: int, db: Session = Depends(get_db)):
    r = db.get(JobRun, run_id)
    if r is None:
        raise NotFound("execução não encontrada")
    if r.status == "queued":
        r.status, r.finished_at, r.cancel_requested = "canceled", utcnow(), True
    elif r.status == "running":
        r.cancel_requested = True
    else:
        raise Conflict(f"execução já finalizada ({r.status})")
    db.add(AuditEvent(actor="operator", action="run.cancel", target=f"run:{r.id}"))
    return ok(ser.run(r))


@router.get("/reports/{run_id}")
def report(run_id: int, format: Literal["markdown", "csv"] = "markdown", db: Session = Depends(get_db),
           settings: Settings = Depends(get_settings)):
    r = db.get(JobRun, run_id)
    if r is None:
        raise NotFound("execução não encontrada")
    if format == "csv":
        body = "﻿" + build_csv(db, run_id, settings.demo_mode)
        return PlainTextResponse(body, media_type="text/csv; charset=utf-8", headers={
            "Content-Disposition": f'attachment; filename="global-hunter-run-{run_id}.csv"'})
    return PlainTextResponse(build_markdown(db, run_id, settings.demo_mode, settings.tz),
                             media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="global-hunter-run-{run_id}.md"'})


# ------------------------------------------------------------------ imports

@router.get("/imports/templates")
def import_templates():
    return ok({"items": imports.templates_info()})


@router.get("/imports/templates/{kind}.csv")
def import_template_csv(kind: str):
    if kind not in imports.TEMPLATES:
        raise NotFound("template inexistente")
    return PlainTextResponse(imports.template_csv(kind), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="template-{kind}.csv"'})


def _context(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        ctx = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValidationFailed("context deve ser JSON") from exc
    if not isinstance(ctx, dict) or not set(ctx) <= {"market", "product_id", "product_name"}:
        raise ValidationFailed("context aceita apenas market, product_id, product_name")
    return {k: str(v)[:200] for k, v in ctx.items()}


async def _read_upload(file: UploadFile, limit: int) -> bytes:
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise AppError(f"arquivo excede {limit} bytes", code="payload_too_large", status_code=413)
    return data


@router.post("/imports/preview")
async def import_preview(kind: str = Form(...), file: UploadFile = File(...), context: str | None = Form(None),
                         db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    raw = await _read_upload(file, settings.max_upload_bytes)
    parsed = imports.parse_csv(kind, raw, max_bytes=settings.max_upload_bytes, context=_context(context),
                                markets=imports.known_markets(db))
    summary = parsed.summary()
    if kind == "products":
        sugg = []
        for r in parsed.rows[:200]:
            if r.get("product_name") and not catalog.find_product(db, name=r["product_name"]):
                for pid, name, ratio in catalog.similar_products(db, r["product_name"]):
                    sugg.append({"row": r["_row"], "field": "product_name",
                                 "message": f"semelhante ao produto #{pid} '{name}' ({ratio}); revisar — não será mesclado"})
        summary["warnings"] = sugg[:200]
    already = db.scalar(select(func.count()).select_from(imports.ImportBatch).where(
        imports.ImportBatch.kind == kind, imports.ImportBatch.sha256 == parsed.sha256))
    summary["already_imported"] = bool(already)
    return ok(summary)


@router.post("/imports/commit")
async def import_commit(kind: str = Form(...), file: UploadFile = File(...), token: str = Form(...),
                        allow_partial: bool = Form(False), context: str | None = Form(None),
                        db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    raw = await _read_upload(file, settings.max_upload_bytes)
    parsed = imports.parse_csv(kind, raw, max_bytes=settings.max_upload_bytes, context=_context(context),
                                markets=imports.known_markets(db))
    cfg = load_config(db)
    result = imports.commit_import(db, parsed, filename=file.filename, allow_partial=allow_partial,
                                   demo=settings.demo_mode, token=token, ttl_hours=cfg.ttl.model_dump())
    db.add(AuditEvent(actor="operator", action="import.commit", target=f"import:{kind}", details=result))
    return ok(result)


# ------------------------------------------------------------------ settings

class AssumptionIn(BaseModel):
    market: str = Field(..., min_length=1, max_length=2)
    key: str
    value: Decimal | None
    currency: str | None = None
    evidence_type: Literal["observed", "estimated", "assumed"] = "assumed"
    source_url: str | None = None
    notes: str | None = Field(None, max_length=500)


def _assumptions(db: Session) -> list[dict]:
    return [{"market": a.market, "key": a.key, "value": a.value, "unit": a.unit, "currency": a.currency,
             "evidence_type": a.evidence_type, "source_url": a.source_url, "verified_at": a.verified_at,
             "notes": a.notes, "updated_at": a.updated_at}
            for a in db.scalars(select(CostAssumption).order_by(CostAssumption.market, CostAssumption.key))]


@router.get("/settings")
def get_settings_route(db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    cfg = load_config(db)
    return ok({
        "config": cfg.model_dump(mode="json"), "config_version": cfg.version(),
        "available_capital_brl": cfg.available_capital_brl,
        "assumptions": _assumptions(db),
        "environment": {  # nunca devolve segredos: apenas presença
            "mode": "demo" if settings.demo_mode else "real", "app_host": settings.app_host,
            "cj_enabled": settings.cj_enabled, "cj_api_key": "configurada" if settings.cj_has_credentials else "ausente",
            "cj_daily_points_budget": settings.cj_daily_points_budget, "fx_bcb_enabled": settings.fx_bcb_enabled,
            "allow_paid_apis": settings.allow_paid_apis, "ai_provider": settings.ai_provider,
            "telegram_enabled": settings.telegram_enabled, "scheduler_enabled": settings.scheduler_enabled,
        },
        "fx_rates": [{"base": r.base, "quote": r.quote, "rate": r.rate, "rate_date": r.rate_date, "source": r.source}
                     for r in load_fx(db)[1].values()],
    })


@router.put("/settings")
def put_settings(body: dict[str, Any], db: Session = Depends(get_db)):
    current = load_config(db).model_dump(mode="json")
    unknown = set(body) - set(current)
    if unknown:
        raise ValidationFailed("campos desconhecidos", details=sorted(unknown))
    try:
        cfg = AppConfig.model_validate({**current, **body})
    except ValidationError as exc:
        raise ValidationFailed("configuração inválida",
                               details=[{"loc": e["loc"], "msg": e["msg"]} for e in exc.errors()]) from exc
    cfg = save_config(db, cfg)
    return ok({"config": cfg.model_dump(mode="json"), "config_version": cfg.version()})


@router.put("/settings/assumptions")
def put_assumption(body: AssumptionIn, db: Session = Depends(get_db)):
    keys = {k: (u, c) for k, u, c, _ in GLOBAL_ASSUMPTIONS + MARKET_ASSUMPTIONS}
    if body.key not in keys:
        raise ValidationFailed(f"chave desconhecida: {body.key}")
    market = body.market.upper()
    if (market == "*") != (body.key in {k for k, *_ in GLOBAL_ASSUMPTIONS}):
        raise ValidationFailed("chave global exige market='*'; chave por mercado exige ISO-2")
    if market != "*" and db.get(Market, market) is None:
        raise ValidationFailed("mercado inexistente")
    unit = keys[body.key][0]
    if body.value is not None:
        if unit == "pct" and not (Decimal(0) <= body.value < Decimal(1)):
            raise ValidationFailed("percentual deve ser fração entre 0 e 1 (0.2 = 20%)")
        if body.value < 0:
            raise ValidationFailed("valor negativo")
    if body.source_url:
        from app.services.csv_safety import validate_public_url

        if err := validate_public_url(body.source_url):
            raise ValidationFailed(f"source_url: {err}")
    a = db.scalar(select(CostAssumption).where(CostAssumption.market == market, CostAssumption.key == body.key))
    a = a or CostAssumption(market=market, key=body.key, unit=unit)
    currency = None
    if unit == "money":
        try:
            currency = check_currency(body.currency or keys[body.key][1] or "")
        except MoneyError as exc:  # moeda inválida derrubaria a pesquisa inteira ao montar Money
            raise ValidationFailed(f"currency: {exc}") from exc
    a.value, a.currency = body.value, currency
    a.evidence_type, a.source_url, a.notes = body.evidence_type, body.source_url, body.notes
    db.add(a)
    db.add(AuditEvent(actor="operator", action="assumption.update", target=f"{market}:{body.key}",
                      details={"value": str(body.value) if body.value is not None else None}))
    db.flush()
    return ok({"market": market, "key": body.key, "value": a.value})


# ------------------------------------------------------------------ scenarios

class MoneyIn(BaseModel):
    amount: Decimal = Field(..., ge=0)  # custo negativo viraria crédito; preço <= 0 é recusado no cálculo
    currency: str = Field(..., min_length=3, max_length=3)

    @field_validator("currency")
    @classmethod
    def _iso_currency(cls, v: str) -> str:
        try:
            return check_currency(v.upper())
        except MoneyError as exc:  # vira 422, não 500
            raise ValueError(str(exc)) from exc

    def m(self) -> Money:
        return Money(self.amount, self.currency.upper())


class ScenarioIn(BaseModel):
    price_final: MoneyIn
    product_cost: MoneyIn
    shipping_cost: MoneyIn
    collected_tax_rate: Decimal = Field(..., ge=0, lt=1)
    seller_borne_taxes: MoneyIn | None = None
    # obrigatórios (zero explícito é válido): omitir não pode virar "gateway grátis" e inflar a margem
    gateway_pct: Decimal = Field(..., ge=0, lt=1)
    gateway_fixed: MoneyIn
    platform_pct: Decimal = Field(Decimal(0), ge=0, lt=1)
    fx_spread_pct: Decimal = Field(Decimal(0), ge=0, lt=1)
    loss_provision_pct: Decimal = Field(Decimal(0), ge=0, lt=1)
    other_variable: MoneyIn | None = None
    cac: MoneyIn | None = None
    cpc: MoneyIn | None = None
    conversion_rate: Decimal | None = Field(None, gt=0, le=1)
    margin_target: Decimal = Field(Decimal("0.25"), gt=0, lt=1)
    fixed_costs_period_brl: Decimal = Field(Decimal(0), ge=0)
    target_profit_brl: Decimal = Field(Decimal(2000), ge=0)
    fx_overrides: dict[str, Decimal] | None = Field(None, description="ex.: {'USD': '5.50'} = BRL por unidade")
    cash: dict[str, Any] | None = None


@router.post("/scenarios/calculate")
def scenarios_calculate(body: ScenarioIn, db: Session = Depends(get_db)):
    # mesmo TTL da análise: taxa vencida vira câmbio ausente (o operador pode informar fx_overrides)
    fx, rows = load_fx(db, max_age_hours=load_config(db).ttl.fx_hours)
    fx_info = {f"{b}/{q}": {"rate": r.rate, "date": r.rate_date, "source": r.source} for (b, q), r in rows.items()}
    for raw_cur, rate in (body.fx_overrides or {}).items():
        try:
            cur = check_currency(raw_cur)
        except MoneyError as exc:
            raise ValidationFailed(f"fx_overrides: {exc}") from exc
        if rate <= 0:
            raise ValidationFailed("taxa de câmbio deve ser positiva")
        fx.add(FxQuote(cur, "BRL", rate, None, "hipótese do operador", "assumed"))
        fx_info[f"{cur}/BRL"] = {"rate": rate, "date": None, "source": "hipótese do operador"}
    cac = body.cac.m() if body.cac else None
    if cac is None and body.cpc and body.conversion_rate:
        cac = Money(body.cpc.amount / body.conversion_rate, body.cpc.currency.upper())
    base = ScenarioInput(
        price_final=body.price_final.m(), product_cost=body.product_cost.m(), shipping_cost=body.shipping_cost.m(),
        collected_tax_rate=body.collected_tax_rate,
        seller_borne_taxes=body.seller_borne_taxes.m() if body.seller_borne_taxes else None,
        gateway=Fee(body.gateway_pct, body.gateway_fixed.m()),
        platform=Fee(body.platform_pct), fx_spread_pct=body.fx_spread_pct, loss_provision_pct=body.loss_provision_pct,
        other_variable=body.other_variable.m() if body.other_variable else None, cac=cac,
        margin_target=body.margin_target, fixed_costs_period_brl=body.fixed_costs_period_brl,
        target_profit_brl=body.target_profit_brl)
    result = calculate_scenario(base, fx).to_dict()
    organic = calculate_scenario(ScenarioInput(**{**base.__dict__, "cac": Money(Decimal(0), "USD")}), fx).to_dict()
    cfg = load_config(db)
    out: dict[str, Any] = {"scenario": result, "organic": organic, "fx_used": fx_info,
                           "note": "Simulação determinística com hipóteses explícitas; não é previsão."}
    upfront = result["values"].get("custo_antecipado_por_pedido")
    if upfront is not None:
        try:
            upfront_brl = fx.convert(Money(Decimal(upfront), "USD"), "BRL").amount
            out["capacity_orders"] = simultaneous_capacity(cfg.available_capital_brl, upfront_brl)
            out["upfront_per_order_brl"] = str(upfront_brl.quantize(Decimal("0.01")))
        except Exception:  # noqa: BLE001
            out["capacity_orders"] = None
    if body.cash:
        try:
            ci = CashFlowInput(**{k: (Decimal(str(v)) if k.endswith("_brl") or k.endswith("_pct") else int(v))
                                  for k, v in body.cash.items()})
            out["cash_projection"] = project_cash(ci)
        except (TypeError, ValueError) as exc:
            raise ValidationFailed(f"parâmetros de caixa inválidos: {exc}") from exc
    return ok(out)


# ------------------------------------------------------------------ shipping

class QuoteIn(BaseModel):
    listing_id: int
    dest_country: str = Field(..., min_length=2, max_length=2)
    postcode: str | None = Field(None, max_length=20)
    quantity: int = Field(1, ge=1, le=100)
    origin_country: str | None = Field(None, min_length=2, max_length=2, description="armazém de origem (opcional)")
    dry_run: bool = True


@router.post("/shipping/quote")
def shipping_quote(body: QuoteIn, db: Session = Depends(get_db), reg: Registry = Depends(registry_dep)):
    lst = db.get(SupplierListing, body.listing_id)
    if lst is None:
        raise NotFound("listing não encontrado")
    market = db.get(Market, body.dest_country.upper())
    if market is None:
        raise ValidationFailed("mercado inexistente")
    h = reg.cj.health()
    needs_detail = lst.provider == "cj" and not lst.external_variant_id
    estimate = {"provider": "cj", "points_estimated": 10 + (10 if needs_detail else 0), "state": h.state.value,
                "quota": h.quota, "live_validated": h.live_validated}
    if lst.provider != "cj":
        return ok({"supported": False, "message": "Fornecedor sem API autorizada: importe a cotação via CSV (template shipping).",
                   "estimate": None})
    if body.dry_run or h.state.value != "ready":
        return ok({"supported": h.state.value == "ready", "dry_run": True, "estimate": estimate,
                   "message": h.message if h.state.value != "ready" else "Confirme para consumir pontos da CJ."})
    if needs_detail:
        raise ValidationFailed("rode uma pesquisa para obter variantes (vid) antes de cotar")
    pc = body.postcode or (market.representative_postcodes or [None])[0]
    # origem: escolha do operador > origem da listing > armazém com estoque (mesma regra do pipeline) > CN
    origin = ((body.origin_country or "").upper() or lst.origin_country
              or catalog.stocked_origin(db, lst, market.code) or "CN")
    try:
        options = reg.cj.quote_shipping(ShippingRequest(lst.external_variant_id, origin, market.code, pc, body.quantity))
    except ProviderUnavailable as exc:
        raise AppError(exc.message, code=f"provider_{exc.state.value}", status_code=502) from exc
    cfg = load_config(db)
    from datetime import timedelta

    saved = []
    for o in options[:10]:
        ev = catalog.new_evidence(db, provider="cj", evidence_type="observed", geo=market.code, units="USD",
                                  source_ref=f"freightCalculate:{lst.external_variant_id}:{origin}->{market.code}",
                                  observed_at=o.collected_at.replace(tzinfo=None),
                                  expires_at=utcnow() + timedelta(hours=cfg.ttl.shipping_hours))
        q = catalog.add_shipping_quote(db, lst, origin_country=origin, dest_country=market.code, postcode=pc,
                                       method=o.method, quantity=body.quantity,
                                       cost=o.total_cost if o.total_cost is not None else o.cost, currency=o.currency,
                                       days_min=o.days_min, days_max=o.days_max, processing_days=None,
                                       tracking=o.tracking, tax_status="unknown", taxes_fee=o.taxes_fee,
                                       evidence_id=ev.id, collected_at=utcnow(),
                                       valid_until=utcnow() + timedelta(hours=cfg.ttl.shipping_hours))
        saved.append(ser.quote(q))
    return ok({"supported": True, "dry_run": False, "quotes": saved, "estimate": estimate})


@router.get("/shipping/quotes")
def list_quotes(page: Page = Depends(), db: Session = Depends(get_db), listing_id: int | None = None,
                dest_country: str | None = Query(None, max_length=2)):
    stmt = select(ShippingQuote)
    if listing_id:
        stmt = stmt.where(ShippingQuote.listing_id == listing_id)
    if dest_country:
        stmt = stmt.where(ShippingQuote.dest_country == dest_country.upper())
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = [ser.quote(q) for q in db.scalars(stmt.order_by(ShippingQuote.collected_at.desc())
                                              .offset(page.offset).limit(page.page_size))]
    return ok(page.wrap(items, total))


# ------------------------------------------------------------------ watchlist

class WatchIn(BaseModel):
    product_id: int
    market: str = Field("*", min_length=1, max_length=2)
    note: str | None = Field(None, max_length=2000)


class WatchPatch(BaseModel):
    note: str | None = Field(None, max_length=2000)


def _watch(db: Session, w: WatchlistItem) -> dict:
    p = db.get(Product, w.product_id)
    events = [{"id": e.id, "kind": e.kind, "payload": e.payload, "run_id": e.run_id, "created_at": e.created_at}
              for e in db.scalars(select(WatchlistEvent).where(WatchlistEvent.item_id == w.id)
                                  .order_by(WatchlistEvent.id.desc()).limit(50))]
    return {"id": w.id, "product_id": w.product_id, "product": p.name if p else None, "market": w.market,
            "note": w.note, "created_at": w.created_at, "events": events}


@router.get("/watchlist")
def list_watch(db: Session = Depends(get_db)):
    return ok({"items": [_watch(db, w) for w in db.scalars(select(WatchlistItem).order_by(WatchlistItem.id.desc()))]})


@router.post("/watchlist", status_code=201)
def add_watch(body: WatchIn, db: Session = Depends(get_db)):
    if db.get(Product, body.product_id) is None:
        raise NotFound("produto não encontrado")
    m = body.market.upper()
    if m != "*" and db.get(Market, m) is None:
        raise ValidationFailed("mercado inexistente")
    if db.scalar(select(WatchlistItem).where(WatchlistItem.product_id == body.product_id, WatchlistItem.market == m)):
        raise Conflict("produto já está na watchlist para este mercado")
    w = WatchlistItem(product_id=body.product_id, market=m, note=body.note)
    db.add(w)
    db.flush()
    return ok(_watch(db, w), 201)


@router.get("/watchlist/{item_id}")
def get_watch(item_id: int, db: Session = Depends(get_db)):
    w = db.get(WatchlistItem, item_id)
    if w is None:
        raise NotFound("item não encontrado")
    return ok(_watch(db, w))


@router.patch("/watchlist/{item_id}")
def patch_watch(item_id: int, body: WatchPatch, db: Session = Depends(get_db)):
    w = db.get(WatchlistItem, item_id)
    if w is None:
        raise NotFound("item não encontrado")
    w.note = body.note
    return ok(_watch(db, w))


@router.delete("/watchlist/{item_id}")
def delete_watch(item_id: int, db: Session = Depends(get_db)):
    w = db.get(WatchlistItem, item_id)
    if w is None:
        raise NotFound("item não encontrado")
    db.delete(w)
    return ok({"deleted": item_id})


@router.get("/fx")
def fx_rates(db: Session = Depends(get_db)):
    return ok({"items": [{"base": r.base, "quote": r.quote, "rate": r.rate, "rate_date": r.rate_date, "source": r.source,
                          "collected_at": r.collected_at} for r in db.scalars(
        select(FxRate).order_by(FxRate.rate_date.desc()).limit(200))],
        "now_utc": datetime.now(UTC)})
