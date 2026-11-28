"""Pipeline de pesquisa (seção 7): descoberta → pré-filtro → sinais → frete → análise → ranking → relatório."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.money import Money, MoneyError
from app.db.base import utcnow
from app.db.session import session_scope
from app.jobs import locks
from app.models import (
    FxRate,
    JobRun,
    JobRunLog,
    Market,
    MarketSignal,
    Opportunity,
    Product,
    ShippingQuote,
    SupplierListing,
    Variant,
    WatchlistEvent,
    WatchlistItem,
)
from app.providers.base import ProviderUnavailable, ShippingRequest
from app.reports.builder import build_csv, build_markdown
from app.services import catalog
from app.services.analysis import analyze, build_context, fx_age_h, load_fx, restricted_hits
from app.services.app_config import AppConfig, load_config
from app.services.finance import FxMissing
from app.services.registry import Registry

log = logging.getLogger(__name__)
LOCK_NAME = "research"
TERMINAL = {"completed", "partial", "failed", "canceled"}


class Canceled(Exception):
    pass


@dataclass
class RunParams:
    countries: list[str]
    max_products: int
    max_quoted: int
    max_markets: int
    search_terms: list[str] = field(default_factory=list)
    discover: bool = True

    @classmethod
    def from_request(cls, cfg: AppConfig, req: dict[str, Any] | None) -> RunParams:
        req = req or {}
        countries = [c.upper() for c in (req.get("countries") or cfg.countries)]
        bad = [c for c in countries if c not in cfg.countries]
        if bad:
            raise ValueError(f"países fora da configuração: {bad}")
        def pick(key: str, default: int) -> int:
            v = req.get(key)
            return default if v is None else int(v)

        mp = pick("max_products", cfg.max_products_per_run)
        mq = pick("max_quoted", cfg.max_quoted_candidates)
        mm = pick("max_markets", cfg.max_markets_per_candidate)
        if not 1 <= mp <= 500:
            raise ValueError("max_products deve estar entre 1 e 500")
        if not 0 <= mq <= 50 or not 1 <= mm <= 15:
            raise ValueError("max_quoted deve estar entre 0 e 50 e max_markets entre 1 e 15")
        return cls(countries=countries, max_products=mp, max_quoted=mq, max_markets=mm,
                   search_terms=list(req.get("search_terms") or cfg.search_terms)[:50],
                   discover=bool(req.get("discover", True)))

    def to_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def create_run(db: Session, cfg: AppConfig, params: RunParams, trigger: str,
               scheduled_for: datetime | None = None) -> JobRun:
    run = JobRun(kind="research", trigger=trigger, status="queued", params=params.to_dict(),
                 config_version=cfg.version(), counters={}, progress={}, unavailable_sources=[], pending_tasks=[],
                 scheduled_for=scheduled_for)
    db.add(run)
    db.flush()
    return run


class RunContext:
    def __init__(self, db: Session, run: JobRun, registry: Registry | None = None, lock_owner: str | None = None):
        self.db, self.run, self.registry, self.lock_owner = db, run, registry, lock_owner
        self.counters: dict[str, int] = dict.fromkeys(
            ["discovered", "candidates", "prefiltered_out", "quotes_fetched", "quotes_cached", "analyzed",
             "provider_calls_failed", "fx_updated"], 0)
        self.unavailable: list[str] = []
        self.pending: list[str] = []

    def commit(self) -> None:
        if self.registry is not None:
            self.registry.cj_usage.flush_into(self.db)
        if self.lock_owner:
            # renova o prazo do lock na mesma transação: execução viva nunca perde o lock por tempo
            locks.refresh(self.db, LOCK_NAME, self.lock_owner, commit=False)
        self.db.commit()

    def log(self, level: str, stage: str, msg: str) -> None:
        self.db.add(JobRunLog(run_id=self.run.id, level=level, stage=stage, message=msg[:2000]))
        self.db.flush()

    def stage(self, name: str, **progress: Any) -> None:
        self.check_cancel()
        self.run.current_stage = name
        self.run.progress = {**(self.run.progress or {}), "stage": name, **progress}
        self.run.counters = dict(self.counters)
        self.commit()

    def check_cancel(self) -> None:
        self.db.refresh(self.run, ["cancel_requested"])
        if self.run.cancel_requested:
            raise Canceled()

    def unavailable_source(self, msg: str) -> None:
        if msg not in self.unavailable:
            self.unavailable.append(msg)


QUEUED_GRACE = timedelta(minutes=10)


def recover_abandoned_runs(db: Session) -> list[int]:
    """Marca como 'failed' execuções cujo processo dono não existe mais (queda, stop.ps1, reinício do SO).

    Uma execução 'running' só é viva enquanto o lock `research` estiver com ela (o dono renova a cada commit);
    uma 'queued' que nunca começou é abandonada após QUEUED_GRACE. Chamado antes de aceitar novo trabalho.
    """
    locks.reap(db, LOCK_NAME)
    holder = locks.holder(db, LOCK_NAME)
    now = utcnow()
    recovered: list[int] = []
    for run in db.scalars(select(JobRun).where(JobRun.status.in_(("queued", "running")))):
        if holder and holder.endswith(f":run{run.id}"):
            continue
        if run.status == "queued" and now - run.created_at < QUEUED_GRACE:
            continue
        reason = ("execução interrompida: o processo terminou antes de finalizar" if run.status == "running"
                  else "execução nunca iniciada: o processo terminou antes de começar")
        run.status, run.error, run.finished_at = "failed", reason, now
        db.add(JobRunLog(run_id=run.id, level="ERROR", stage=run.current_stage or "-", message=reason))
        recovered.append(run.id)
    if recovered:
        db.commit()
        log.warning("execuções abandonadas recuperadas", extra={"ctx": {"run_ids": recovered}})
    return recovered


def execute_run(run_id: int, settings: Settings, registry: Registry, db_path: Path | str | None = None) -> str:
    """Executa uma pesquisa. Seguro para chamar de thread (API), scheduler ou CLI."""
    db_path = db_path or settings.active_db_path
    owner = f"{locks.owner_id()}:run{run_id}"
    with session_scope(db_path) as db:
        run = db.get(JobRun, run_id)
        if run is None or run.status != "queued":
            return run.status if run else "missing"
        if not locks.acquire(db, LOCK_NAME, owner):
            run.status, run.error, run.finished_at = "failed", "outra pesquisa em execução (lock ativo)", utcnow()
            db.commit()
            return "failed"
        try:
            run.status, run.started_at = "running", utcnow()
            db.commit()
            ctx = RunContext(db, run, registry, lock_owner=owner)
            registry.cj_usage.run_id = run.id
            try:
                _pipeline(ctx, settings, registry)
                run.status = "partial" if ctx.unavailable or ctx.counters["provider_calls_failed"] else "completed"
            except Canceled:
                db.rollback()
                run.status = "canceled"
                ctx.log("WARNING", run.current_stage or "-", "cancelado pelo operador")
            except Exception as exc:  # noqa: BLE001 — registrar e falhar a execução, nunca derrubar o processo
                db.rollback()
                log.exception("falha na pesquisa", extra={"ctx": {"run_id": run_id}})
                run.status, run.error = "failed", f"{type(exc).__name__}: {exc}"[:2000]
                ctx.log("ERROR", run.current_stage or "-", run.error)
            finally:
                registry.cj_usage.flush_into(db)
                registry.cj_usage.run_id = None
            registry.cj_usage.flush_into(db)
            run.counters = dict(ctx.counters)
            run.unavailable_sources = ctx.unavailable
            run.pending_tasks = ctx.pending[:500]
            run.finished_at = utcnow()
            db.commit()
            if run.status in ("completed", "partial", "canceled"):
                _write_reports(db, run, settings)
            return run.status
        finally:
            locks.release(db, LOCK_NAME, owner)


def _write_reports(db: Session, run: JobRun, settings: Settings) -> None:
    out = settings.exports_dir / ("demo" if settings.demo_mode else "real")
    out.mkdir(parents=True, exist_ok=True)
    (out / f"run-{run.id}.md").write_text(build_markdown(db, run.id, settings.demo_mode), encoding="utf-8")
    (out / f"run-{run.id}.csv").write_text(build_csv(db, run.id, settings.demo_mode), encoding="utf-8-sig")


def _pipeline(ctx: RunContext, settings: Settings, registry: Registry) -> None:
    db = ctx.db
    cfg = load_config(db)
    params = RunParams(**ctx.run.params)
    cj = registry.cj
    if settings.demo_mode:
        # Demo nunca chama APIs externas: usa apenas fixtures sintéticas do banco demo.
        cj_ready = False
        ctx.log("INFO", "config", "modo DEMO: chamadas externas desativadas")
    else:
        cj_ready = cj.health().state.value == "ready"
        if not cj_ready:
            ctx.unavailable_source(f"CJdropshipping: {cj.health().state.value} — {cj.health().message}")

    # 1. FX
    ctx.stage("fx")
    if not settings.demo_mode:
        _refresh_fx(ctx, cfg, registry, params)

    # 2. Descoberta (CJ). CSV importado já está no banco.
    ctx.stage("discover")
    if params.discover and cj_ready:
        _discover_cj(ctx, cfg, registry, params)

    # 3. Pool de candidatos + pré-filtro
    ctx.stage("prefilter")
    listings = list(db.scalars(select(SupplierListing).join(Variant).join(Product)
                               .where(Product.status == "active")
                               .order_by(SupplierListing.updated_at.desc()).limit(params.max_products * 5)))
    seen_products: set[int] = set()
    candidates: list[SupplierListing] = []
    fx_table, _ = load_fx(db, max_age_hours=cfg.ttl.fx_hours)
    cost_usd: dict[int, Decimal | None] = {}

    def usd_cost(lst: SupplierListing) -> Decimal | None:
        """Custo comparável em USD (teto e ordenação); None quando sem preço ou sem câmbio."""
        if lst.id not in cost_usd:
            try:
                cost_usd[lst.id] = (fx_table.convert(Money(lst.price, lst.currency), "USD").amount
                                    if lst.price is not None and lst.currency else None)
            except (FxMissing, MoneyError):
                cost_usd[lst.id] = None
        return cost_usd[lst.id]

    # listing CJ "base" (sem vid) é substituída pelas variantes detalhadas quando estas já existem
    detailed_cj = {lst.external_id for lst in listings if lst.provider == "cj" and lst.external_variant_id}
    for lst in listings:
        if lst.provider == "cj" and not lst.external_variant_id and lst.external_id in detailed_cj:
            continue
        p = lst.variant.product
        if p.id not in seen_products and len(seen_products) >= params.max_products:
            continue
        hits = restricted_hits(p, cfg)
        if hits:  # mantido no pool para aparecer como `blocked` com motivo explícito
            ctx.counters["blocked"] = ctx.counters.get("blocked", 0) + 1
            ctx.log("INFO", "prefilter", f"produto {p.id} '{p.name}' bloqueado: {', '.join(hits)}")
        cost = usd_cost(lst)
        if cost is not None and cost > cfg.cost_ceiling_usd:
            ctx.counters["prefiltered_out"] += 1
            ctx.log("INFO", "prefilter", f"listing {lst.id} custo {lst.price} {lst.currency} (~{cost:.2f} USD) acima do teto")
            continue
        seen_products.add(p.id)  # conta o produto só depois de passar no filtro de custo
        candidates.append(lst)
    ctx.counters["candidates"] = len(candidates)
    if not candidates:
        ctx.pending.append("Nenhum produto no banco: importe um CSV de produtos ou configure CJ_API_KEY.")

    # 4. Sinais disponíveis por mercado → ordenar preliminares por sinais comprováveis
    ctx.stage("signals", candidates=len(candidates))
    markets = {m.code: m for m in db.scalars(select(Market).where(Market.code.in_(params.countries)))}
    product_ids = list({lst.variant.product_id for lst in candidates})
    signal_markets = demand_markets(db, product_ids, params.countries)
    market_plan: dict[int, list[str]] = {}
    for lst in candidates:
        pid = lst.variant.product_id
        with_sig = [c for c in params.countries if c in signal_markets.get(pid, set())]
        rest = [c for c in params.countries if c not in with_sig]
        market_plan[lst.id] = (with_sig + rest)[: params.max_markets]
        if not with_sig:
            ctx.pending.append(f"Importar demanda (Keyword Planner/Trends) para '{lst.variant.product.name}' "
                               f"em {', '.join(market_plan[lst.id][:3])}")
    # custo comparado em USD: preço nominal em moedas diferentes não ordena (JPY barato ≠ "caro")
    candidates.sort(key=lambda lst: (-len(signal_markets.get(lst.variant.product_id, set())),
                                     c if (c := usd_cost(lst)) is not None else Decimal(10**6)))

    # 5. Frete somente para os candidatos promissores
    ctx.stage("shipping")
    # listing efetivamente analisado por (candidato, mercado): a cotação CJ pode ficar numa listing por variante
    analysis_target: dict[tuple[int, str], SupplierListing] = {}
    for i, lst in enumerate(candidates[: params.max_quoted]):
        ctx.check_cancel()
        for mcode in market_plan[lst.id]:
            analysis_target[(lst.id, mcode)] = _ensure_quote(ctx, cfg, registry, lst, markets[mcode], cj_ready)
        ctx.run.progress = {**(ctx.run.progress or {}), "quoted_candidates": i + 1}
        ctx.commit()
    for lst in candidates[params.max_quoted:]:
        ctx.pending.append(f"Frete não consultado (fora do limite de {params.max_quoted} candidatos): {lst.variant.sku}")

    # 6. Análise
    ctx.stage("analyze")
    actx = build_context(db, cfg, product_ids, demo=settings.demo_mode)
    analyzed: set[tuple[int, str]] = set()
    for lst in candidates:
        ctx.check_cancel()
        for mcode in market_plan[lst.id]:
            target = analysis_target.get((lst.id, mcode), lst)
            if (target.id, mcode) in analyzed:  # nunca duas oportunidades para a mesma listing+mercado
                continue
            analyzed.add((target.id, mcode))
            res = analyze(db, actx, target, mcode, demo=settings.demo_mode)
            sr = res["score"]
            db.add(Opportunity(
                run_id=ctx.run.id, product_id=res["product_id"], variant_id=res["variant_id"],
                listing_id=res["listing_id"], market=mcode, status=res["status"], status_reasons=res["status_reasons"],
                score_observed=sr.score_observed, coverage=sr.coverage, confidence=sr.confidence,
                score_adjusted=sr.score_adjusted,
                suggested_price=res["price_final"].amount if res["price_final"] else None,
                price_currency=res["price_final"].currency if res["price_final"] else None,
                price_basis=res["price_basis"], landed_cost_usd=res["landed_cost_usd"],
                contribution_pre_ads=res["contribution_pre_ads"], margin_pre_ads=res["margin_pre_ads"],
                delivery_days_max=res["delivery_days_max"], cash_upfront_brl=res["cash_upfront_brl"],
                breakdown=sr.to_dict(), finance=res["finance"], missing=res["missing"],
                evidence_ids=res["evidence_ids"], config_version=ctx.run.config_version or cfg.version()))
            ctx.counters["analyzed"] += 1
        db.flush()

    # 7. Comparação e watchlist
    ctx.stage("compare")
    _compare_previous(ctx)


def demand_markets(db: Session, product_ids: list[int], countries: list[str]) -> dict[int, set[str]]:
    """Mercados com sinal de demanda por produto, só entre os pedidos na execução (priorizam as cotações)."""
    out: dict[int, set[str]] = {}
    for s in db.scalars(select(MarketSignal).where(MarketSignal.product_id.in_(product_ids),
                                                   MarketSignal.market.in_(countries))):
        out.setdefault(s.product_id, set()).add(s.market)
    return out


def _refresh_fx(ctx: RunContext, cfg: AppConfig, registry: Registry, params: RunParams) -> None:
    db = ctx.db
    needed = {"USD"} | {m.currency for m in db.scalars(select(Market).where(Market.code.in_(params.countries)))}
    needed.discard("BRL")
    today = datetime.now(UTC).date()
    for cur in sorted(needed):
        latest = db.scalar(select(FxRate).where(FxRate.base == cur, FxRate.quote == "BRL")
                           .order_by(FxRate.rate_date.desc(), FxRate.collected_at.desc()).limit(1))
        # mesma idade usada por load_fx (data da cotação na fonte), senão uma taxa antiga importada hoje bloqueia o BCB
        if latest and fx_age_h(latest) <= cfg.ttl.fx_hours:
            continue
        if not registry.fx.enabled:
            if not latest:
                ctx.pending.append(f"Importar câmbio {cur}/BRL (BCB desativado)")
            continue
        try:
            r = registry.fx.fetch_latest(cur, today)
        except (ProviderUnavailable, ValueError) as exc:
            ctx.counters["provider_calls_failed"] += 1
            ctx.unavailable_source(f"BCB PTAX: {getattr(exc, 'message', str(exc))}")
            if not latest:
                ctx.pending.append(f"Importar câmbio {cur}/BRL manualmente (template fx)")
            continue
        if r is None:
            ctx.pending.append(f"BCB sem cotação recente para {cur}")
            continue
        exists = db.scalar(select(FxRate).where(FxRate.base == cur, FxRate.quote == "BRL",
                                                FxRate.rate_date == r.rate_date, FxRate.source == "bcb_ptax"))
        if exists:
            exists.collected_at = utcnow()
            continue
        ev = catalog.new_evidence(db, provider="bcb_ptax", evidence_type="observed",
                                  source_url=r.source_url, units=f"BRL/{cur}",
                                  observed_at=datetime.combine(r.rate_date, datetime.min.time()),
                                  notes="PTAX boletim de Fechamento (cotacaoVenda); taxa de referência")
        db.add(FxRate(base=cur, quote="BRL", rate=r.brl_per_unit, rate_date=r.rate_date, source="bcb_ptax",
                      evidence_id=ev.id))
        ctx.counters["fx_updated"] += 1
    ctx.commit()


def _discover_cj(ctx: RunContext, cfg: AppConfig, registry: Registry, params: RunParams) -> None:
    db = ctx.db
    cj = registry.cj
    supplier = catalog.get_or_create_supplier(db, "CJdropshipping", "cj", "https://cjdropshipping.com")
    found = 0
    for term in params.search_terms:
        if found >= params.max_products:
            break
        ctx.check_cancel()
        try:
            page = cj.discover(term, None, size=min(20, params.max_products - found))
        except ProviderUnavailable as exc:
            ctx.counters["provider_calls_failed"] += 1
            ctx.unavailable_source(f"CJ discover: {exc.message}")
            if exc.state.value in ("quota_exhausted", "error", "needs_approval"):
                break
            continue
        for item in page.items:
            ev = catalog.new_evidence(db, provider="cj", evidence_type="observed", source_url=item.source_url,
                                      source_ref=f"listV2:{item.external_id}", units="USD",
                                      observed_at=utcnow(), notes=f"busca '{term}'; sellPrice pode ser faixa",
                                      expires_at=utcnow() + timedelta(hours=cfg.ttl.price_hours),
                                      raw={k: str(v) for k, v in item.raw_fields.items()})
            product = catalog.upsert_product(db, name=item.name, category=item.category, provider="cj",
                                             external_id=item.external_id, image_url=item.image_url,
                                             image_source="CJdropshipping")
            variant = catalog.upsert_variant(db, product, sku=item.sku or item.external_id, name="(produto base)")
            listing = catalog.upsert_listing(db, supplier=supplier, variant=variant, provider="cj",
                                             external_id=item.external_id, external_variant_id="",
                                             price=item.price_min, currency="USD", origin_country=None,
                                             url=item.source_url, evidence=ev)
            if item.warehouse_inventory is not None:
                catalog.add_inventory(db, listing, country_code=None, quantity=item.warehouse_inventory, evidence=ev)
            found += 1
        ctx.counters["discovered"] = found
        ctx.commit()
    ctx.log("INFO", "discover", f"CJ: {found} produtos descobertos")


def _ensure_variant_details(ctx: RunContext, registry: Registry, lst: SupplierListing) -> list[SupplierListing]:
    """Para listings CJ sem vid, busca detalhes (10 pontos) e cria listings por variante."""
    if lst.provider != "cj" or lst.external_variant_id:
        return [lst]
    known = list(ctx.db.scalars(select(SupplierListing).where(
        SupplierListing.provider == "cj", SupplierListing.external_id == lst.external_id,
        SupplierListing.external_variant_id.is_not(None), SupplierListing.external_variant_id != "").order_by(SupplierListing.id)))
    if known:
        return known[:5]
    try:
        detail = registry.cj.get_product(lst.external_id)
    except ProviderUnavailable as exc:
        ctx.counters["provider_calls_failed"] += 1
        ctx.unavailable_source(f"CJ product/query: {exc.message}")
        return []
    if detail is None:
        return []
    db = ctx.db
    product = lst.variant.product
    out = []
    for v in detail.variants[:5]:  # limita variantes por produto para conter quota
        ev = catalog.new_evidence(db, provider="cj", evidence_type="observed", source_url=detail.source_url,
                                  source_ref=f"query:{detail.external_id}/{v.external_variant_id}", units="USD",
                                  observed_at=utcnow())
        var = catalog.upsert_variant(db, product, sku=v.sku, name=v.name, attributes=v.attributes, weight_g=v.weight_g,
                                     dims=(v.length_mm, v.width_mm, v.height_mm))
        nl = catalog.upsert_listing(db, supplier=lst.supplier, variant=var, provider="cj", external_id=lst.external_id,
                                    external_variant_id=v.external_variant_id, price=v.price, currency="USD",
                                    origin_country=None, url=detail.source_url, evidence=ev)
        for inv in v.inventories:
            catalog.add_inventory(db, nl, country_code=inv.get("country_code"), quantity=inv.get("quantity"), evidence=ev)
        out.append(nl)
    ctx.commit()
    return out


def _has_fresh_quote(db: Session, listing_id: int, market_code: str) -> bool:
    return db.scalar(select(ShippingQuote.id).where(ShippingQuote.listing_id == listing_id,
                                                    ShippingQuote.dest_country == market_code,
                                                    ShippingQuote.quantity == 1,
                                                    ShippingQuote.valid_until >= utcnow(),
                                                    ShippingQuote.collected_at <= utcnow() + timedelta(minutes=5))
                     .limit(1)) is not None


def _ensure_quote(ctx: RunContext, cfg: AppConfig, registry: Registry, lst: SupplierListing, market: Market,
                  cj_ready: bool) -> SupplierListing:
    """Garante cotação de frete e devolve a listing que deve ser analisada (a que recebeu a cotação)."""
    db = ctx.db
    if _has_fresh_quote(db, lst.id, market.code):
        ctx.counters["quotes_cached"] += 1
        return lst
    if not (cj_ready and lst.provider == "cj"):
        ctx.pending.append(f"Importar frete de {lst.supplier.name} {lst.external_id} para {market.code}")
        return lst
    targets = _ensure_variant_details(ctx, registry, lst)
    if not targets:
        return lst
    t = targets[0]  # 1 variante representativa por mercado na etapa de cotação
    if _has_fresh_quote(db, t.id, market.code):
        ctx.counters["quotes_cached"] += 1
        return t
    origin = catalog.stocked_origin(db, t, market.code) or "CN"
    pc = (market.representative_postcodes or [None])[0]
    try:
        options = registry.cj.quote_shipping(ShippingRequest(t.external_variant_id, origin, market.code, pc))
    except ProviderUnavailable as exc:
        ctx.counters["provider_calls_failed"] += 1
        ctx.unavailable_source(f"CJ freightCalculate: {exc.message}")
        return t
    ctx.counters["quotes_fetched"] += 1
    for o in options[:5]:
        ev = catalog.new_evidence(db, provider="cj", evidence_type="observed",
                                  source_ref=f"freightCalculate:{t.external_variant_id}:{origin}->{market.code}",
                                  geo=market.code, units="USD", observed_at=o.collected_at.replace(tzinfo=None),
                                  notes=f"CEP representativo {pc}; cobertura limitada",
                                  expires_at=utcnow() + timedelta(hours=cfg.ttl.shipping_hours))
        catalog.add_shipping_quote(db, t, origin_country=origin, dest_country=market.code, postcode=pc,
                                   # totalPostageFee = postagem + impostos/desembaraço/tarifas (doc CJ)
                                   method=o.method, cost=o.total_cost if o.total_cost is not None else o.cost,
                                   currency=o.currency, days_min=o.days_min,
                                   days_max=o.days_max, processing_days=None, tracking=o.tracking,
                                   tax_status="unknown", taxes_fee=o.taxes_fee, evidence_id=ev.id,
                                   collected_at=utcnow(), valid_until=utcnow() + timedelta(hours=cfg.ttl.shipping_hours))
    ctx.commit()
    return t


def _compare_previous(ctx: RunContext) -> None:
    db = ctx.db
    prev = db.scalar(select(JobRun).where(JobRun.id < ctx.run.id, JobRun.status.in_(("completed", "partial")))
                     .order_by(JobRun.id.desc()).limit(1))
    if prev is None:
        return
    old = {(o.listing_id, o.market): o for o in db.scalars(select(Opportunity).where(Opportunity.run_id == prev.id))}
    status_changes = score_changes = 0
    watch = {(w.product_id, w.market): w for w in db.scalars(select(WatchlistItem))}
    for o in db.scalars(select(Opportunity).where(Opportunity.run_id == ctx.run.id)):
        before = old.get((o.listing_id, o.market))
        if not before:
            continue
        events = []
        if before.status != o.status:
            status_changes += 1
            events.append(("status_change", {"from": before.status, "to": o.status}))
        if before.score_adjusted is not None and o.score_adjusted is not None \
                and abs(o.score_adjusted - before.score_adjusted) > 5:
            score_changes += 1
            events.append(("score_change", {"from": str(before.score_adjusted), "to": str(o.score_adjusted)}))
        if before.landed_cost_usd is not None and o.landed_cost_usd is not None \
                and before.landed_cost_usd != o.landed_cost_usd:
            events.append(("price_change", {"from": str(before.landed_cost_usd), "to": str(o.landed_cost_usd)}))
        w = watch.get((o.product_id, o.market)) or watch.get((o.product_id, "*"))
        if w:
            for kind, payload in events:
                db.add(WatchlistEvent(item_id=w.id, run_id=ctx.run.id, kind=kind,
                                      payload={**payload, "market": o.market, "opportunity_id": o.id}))
    ctx.run.progress = {**(ctx.run.progress or {}), "comparison": {
        "previous_run_id": prev.id, "status_changes": status_changes, "score_changes": score_changes}}
    db.flush()
