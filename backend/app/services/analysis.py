"""Análise por (variante, listing, mercado): cenários financeiros, dimensões do score, confiança e gates."""

from __future__ import annotations

import re
import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.money import Money
from app.models import (
    AdObservation,
    CompetitorOffer,
    CostAssumption,
    Evidence,
    FxRate,
    InventorySnapshot,
    Market,
    MarketSignal,
    Product,
    ShippingQuote,
    SupplierListing,
    TrendPoint,
)
from app.services.app_config import AppConfig
from app.services.finance import (
    Fee,
    FxMissing,
    FxQuote,
    FxTable,
    ScenarioInput,
    calculate_scenario,
    simultaneous_capacity,
)
from app.services.scoring import (
    DELIVERY_POINTS,
    GROWTH_POINTS,
    MARGIN_POINTS,
    MIN_PERCENTILE_SAMPLE,
    QUALITY_BY_EVIDENCE,
    RISK_LEVEL_SCORE,
    SEARCH_VOLUME_POINTS,
    DimensionScore,
    GateInput,
    combine,
    competition_rubric,
    creative_rubric,
    evaluate_gates,
    freshness_score,
    interpolate,
    percentile_rank,
)

CAPACITY_POINTS = [(Decimal(0), Decimal(0)), (Decimal(1), Decimal(20)), (Decimal(2), Decimal(40)),
                   (Decimal(5), Decimal(70)), (Decimal(10), Decimal(100))]


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


# tolerância de relógio; além disso, um horário de fonte no futuro é inválido, não "fresco"
FUTURE_SKEW = timedelta(minutes=5)
UNKNOWN_AGE_H = Decimal(10**6)


def _age_h(ts: datetime | None) -> Decimal:
    if ts is None:
        return UNKNOWN_AGE_H
    now = _now()
    if ts > now + FUTURE_SKEW:
        return UNKNOWN_AGE_H
    return Decimal(max(0, int((now - ts).total_seconds()))) / Decimal(3600)


def _day_end_age_h(d: date) -> Decimal:
    """Idade pelo fim do dia da fonte; um dia futuro é inválido (idade desconhecida)."""
    if d > _now().date():
        return UNKNOWN_AGE_H
    return _age_h(min(datetime.combine(d, datetime.max.time()), _now()))


def restricted_hits(product: Product, cfg: AppConfig) -> list[str]:
    """Casamento por início de palavra em texto normalizado (sem acentos): 'vitamin' casa 'vitamínico'."""
    from app.services.catalog import normalize_name

    text = " " + normalize_name(f"{product.name} {product.category or ''}")
    hits = []
    for kw in cfg.restricted_keywords:
        needle = normalize_name(kw)
        if needle and re.search(r"(?<![a-z0-9])" + re.escape(needle), text):
            hits.append(kw)
    return hits


def fx_age_h(r: FxRate) -> Decimal:
    """Idade da taxa: a maior entre coleta e data da cotação na fonte (fins de semana não contam, PTAX não publica)."""
    by_collect = _age_h(r.collected_at)
    by_source = _day_end_age_h(r.rate_date)
    if by_source == UNKNOWN_AGE_H:
        return UNKNOWN_AGE_H
    weekend_days = sum(1 for i in range(1, (_now().date() - r.rate_date).days + 1)
                       if (r.rate_date + timedelta(days=i)).weekday() >= 5)
    return max(by_collect, max(Decimal(0), by_source - Decimal(24 * weekend_days)))


def load_fx(db: Session, max_age_hours: int | None = None) -> tuple[FxTable, dict[tuple[str, str], FxRate]]:
    """Última taxa por par. Com `max_age_hours`, taxas coletadas há mais tempo ficam fora (viram câmbio ausente)."""
    table = FxTable()
    latest: dict[tuple[str, str], FxRate] = {}
    for r in db.scalars(select(FxRate).order_by(FxRate.rate_date.asc(), FxRate.collected_at.asc())):
        latest[(r.base, r.quote)] = r
    if max_age_hours is not None:
        latest = {k: r for k, r in latest.items() if fx_age_h(r) <= max_age_hours}
    for (b, q), r in latest.items():
        table.add(FxQuote(b, q, r.rate, r.rate_date, r.source))
    return table, latest


def _trend_age_h(points: list[TrendPoint], ev: Evidence | None) -> Decimal:
    """Idade da série Trends pela data do último ponto (fonte), nunca só pelo upload."""
    ages = [_age_h(ev.collected_at)] if ev else []
    if points:
        ages.append(_day_end_age_h(max(p.point_date for p in points)))
    return max(ages) if ages else _age_h(None)


def growth_28d(points: list[TrendPoint]) -> tuple[Decimal | None, str]:
    """Média dos últimos 28 dias vs 28 anteriores, dentro da MESMA série/consulta."""
    if not points:
        return None, "sem série"
    last = max(p.point_date for p in points)
    cur = [p.value for p in points if last - timedelta(days=27) <= p.point_date <= last and p.value is not None]
    prev = [p.value for p in points
            if last - timedelta(days=55) <= p.point_date < last - timedelta(days=27) and p.value is not None]
    if not cur or not prev:
        return None, "cobertura insuficiente (precisa de 56 dias)"
    m_cur, m_prev = sum(cur) / len(cur), sum(prev) / len(prev)
    if m_prev == 0:
        return None, "emergente (base zero)" if m_cur > 0 else "sem interesse"
    return (m_cur - m_prev) / m_prev, "ok"


@dataclass
class Context:
    cfg: AppConfig
    fx: FxTable
    fx_rows: dict[tuple[str, str], FxRate]
    assumptions: dict[tuple[str, str], CostAssumption]
    markets: dict[str, Market]
    demand_samples: dict[tuple[str, str], list[Decimal]] = field(default_factory=dict)
    evidence_cache: dict[int, Evidence] = field(default_factory=dict)
    demo: bool = False
    demo_evidence_seen: bool = False


def build_context(db: Session, cfg: AppConfig, product_ids: list[int], demo: bool = False) -> Context:
    fx, rows = load_fx(db, max_age_hours=cfg.ttl.fx_hours)
    assumptions = {(a.market, a.key): a for a in db.scalars(select(CostAssumption))}
    markets = {m.code: m for m in db.scalars(select(Market))}
    ctx = Context(cfg, fx, rows, assumptions, markets, demo=demo)
    samples: dict[tuple[str, str], list[Decimal]] = defaultdict(list)
    if product_ids:
        best: dict[tuple[int, str], Decimal] = {}
        for s in db.scalars(select(MarketSignal).where(MarketSignal.product_id.in_(product_ids),
                                                       MarketSignal.metric == "kp_avg_monthly_searches")):
            if s.value is not None:
                k = (s.product_id, s.market)
                best[k] = max(best.get(k, Decimal(0)), s.value)
        for (_, market), v in best.items():
            samples[("kp_avg_monthly_searches", market)].append(v)
    ctx.demand_samples = dict(samples)
    return ctx


def _ev(db: Session, ctx: Context, ev_id: int | None) -> Evidence | None:
    if ev_id is None:
        return None
    if ev_id not in ctx.evidence_cache:
        ev = db.get(Evidence, ev_id)
        if ev is None:
            return None
        ctx.evidence_cache[ev_id] = ev
    return ctx.evidence_cache[ev_id]


_CURRENT_CTX: list[Context] = []


def _quality(ev: Evidence | None) -> Decimal:
    """Demo vale como 'observed' SOMENTE no banco demo (para demonstrar o fluxo); no real vale 0 e bloqueia."""
    if ev is None:
        return Decimal(0)
    if ev.evidence_type == "demo":
        ctx = _CURRENT_CTX[-1] if _CURRENT_CTX else None
        if ctx is not None:
            ctx.demo_evidence_seen = True
            if ctx.demo:
                return QUALITY_BY_EVIDENCE["observed"]
        return Decimal(0)
    return QUALITY_BY_EVIDENCE.get(ev.evidence_type, Decimal(0))


def _assumption_quality(ctx: Context, a: CostAssumption | None) -> Decimal:
    if a is None:
        return Decimal(0)
    if a.evidence_type == "demo":
        return QUALITY_BY_EVIDENCE["observed"] if ctx.demo else Decimal(0)
    return QUALITY_BY_EVIDENCE.get(a.evidence_type, Decimal(0))


def _assumption(ctx: Context, market: str, key: str) -> CostAssumption | None:
    a = ctx.assumptions.get((market, key))
    return a if a and a.value is not None else None


def analyze(db: Session, ctx: Context, listing: SupplierListing, market_code: str, *, demo: bool) -> dict[str, Any]:
    _CURRENT_CTX.append(ctx)
    ctx.demo_evidence_seen = False
    try:
        return _analyze(db, ctx, listing, market_code, demo=demo)
    finally:
        _CURRENT_CTX.pop()


def _analyze(db: Session, ctx: Context, listing: SupplierListing, market_code: str, *, demo: bool) -> dict[str, Any]:
    cfg = ctx.cfg
    variant = listing.variant
    product = variant.product
    market = ctx.markets[market_code]
    ttl = cfg.ttl
    missing: list[str] = []
    evidence_ids: list[int] = []
    essentials: dict[str, str] = {}
    extra_not_viable: list[str] = []

    blocked = [f"palavra/categoria restrita: {h}" for h in restricted_hits(product, cfg)]

    # ---------------- custo do produto
    price_ev = _ev(db, ctx, listing.price_evidence_id)
    product_cost = Money(listing.price, listing.currency) if listing.price is not None and listing.currency else None
    if product_cost is None:
        essentials["product_cost"] = "missing"
        missing.append("custo do produto")
    else:
        evidence_ids.append(listing.price_evidence_id)  # type: ignore[arg-type]
        essentials["product_cost"] = "expired" if _age_h(price_ev.observed_at or price_ev.collected_at if price_ev else None) \
            > ttl.price_hours else "ok"

    # ---------------- frete
    # análise é por pedido de 1 unidade: cotações multi-unidade não são comparáveis
    quotes = list(db.scalars(select(ShippingQuote).where(ShippingQuote.listing_id == listing.id,
                                                         ShippingQuote.dest_country == market_code,
                                                         ShippingQuote.quantity == 1)
                             .order_by(ShippingQuote.collected_at.desc()).limit(20)))
    valid = [q for q in quotes if (q.valid_until is None or q.valid_until >= _now())
             and q.collected_at <= _now() + FUTURE_SKEW]
    pool = valid or quotes
    quote: ShippingQuote | None = None
    if pool:
        def landed(q: ShippingQuote) -> Decimal:
            try:
                return ctx.fx.convert(Money(q.cost, q.currency), "USD").amount
            except FxMissing:
                return Decimal(10**9)
        quote = min(pool, key=lambda q: (landed(q), q.days_max or 999))
        evidence_ids.append(quote.evidence_id)
        essentials["shipping"] = "ok" if valid else "expired"
    else:
        essentials["shipping"] = "missing"
        missing.append(f"cotação de frete para {market_code}")
    shipping_cost = Money(quote.cost, quote.currency) if quote else None

    # ---------------- estoque (não inferir país pelo nome do armazém)
    inv = list(db.scalars(select(InventorySnapshot).where(InventorySnapshot.listing_id == listing.id)
                          .order_by(InventorySnapshot.collected_at.desc()).limit(50)))
    stock_qty: int | None = None
    if inv:
        # snapshot mais recente por armazém/país; usa o da origem cotada, senão soma os armazéns conhecidos
        per_country: dict[str | None, InventorySnapshot] = {}
        for snap in inv:
            per_country.setdefault(snap.country_code, snap)
        origin = quote.origin_country if quote else None
        chosen = [per_country[origin]] if origin in per_country else list(per_country.values())
        known = [c for c in chosen if c.quantity is not None]
        stock_qty = sum(c.quantity for c in known) if known else None  # type: ignore[misc]
        evidence_ids.extend(c.evidence_id for c in chosen)
        if stock_qty is None:
            essentials["stock"] = "missing"
        elif stock_qty <= 0:
            essentials["stock"] = "ok"
            extra_not_viable.append("estoque observado zerado" + (f" na origem {origin}" if origin in per_country else ""))
        else:
            oldest = min(c.collected_at for c in known)
            essentials["stock"] = "expired" if _age_h(oldest) > ttl.inventory_hours else "ok"
    else:
        essentials["stock"] = "missing"
        missing.append("estoque do fornecedor")

    # ---------------- tributos e taxas
    tax = _assumption(ctx, market_code, "collected_tax_rate")
    essentials["taxes"] = "ok" if tax else "missing"
    if not tax:
        missing.append(f"tributo cobrado do cliente em {market_code} (collected_tax_rate)")
    gw = _assumption(ctx, "*", "gateway_fee_pct")
    gw_fixed_a = _assumption(ctx, "*", "gateway_fee_fixed")
    # as duas partes da tarifa são obrigatórias (zero explícito é válido): vazio nunca vira zero em silêncio
    essentials["payment_fees"] = "ok" if gw and gw_fixed_a else "missing"
    if not gw:
        missing.append("taxa do gateway (gateway_fee_pct)")
    if not gw_fixed_a:
        missing.append("tarifa fixa do gateway (gateway_fee_fixed; informe 0 se não houver)")
    optional_missing = [k for k in ("platform_fee_pct", "fx_spread_pct", "loss_provision_pct")
                        if not _assumption(ctx, "*", k)]
    for k in optional_missing:
        missing.append(f"hipótese não informada: {k} (calculado sem esse custo)")

    # ---------------- preço sugerido
    offers = list(db.scalars(select(CompetitorOffer).where(CompetitorOffer.product_id == product.id,
                                                           CompetitorOffer.market == market_code)))
    unit_prices: list[Decimal] = []
    stale = 0
    for o in offers:
        if _age_h(o.observed_at) > ttl.competitors_hours:
            stale += 1  # preço vencido não define preço sugerido (o score de concorrência só decai)
            continue
        try:
            if o.shipping_price is None:
                # frete desconhecido não é frete grátis: o preço entregue ficaria subestimado
                missing.append("oferta ignorada: frete do concorrente não informado (use 0 se for grátis)")
                continue
            total = o.price + o.shipping_price
            if o.includes_tax is None:
                # sem saber se o preço tem tributo, a mediana poderia subestimar o preço bruto
                missing.append("oferta ignorada: includes_tax não informado")
                continue
            if o.includes_tax is False:
                # preço sem tributo: normaliza para bruto, pois o cenário desconta o tributo cobrado do cliente
                if not tax:
                    missing.append(f"oferta sem tributo ignorada: falta collected_tax_rate de {market_code}")
                    continue
                total = total * (1 + tax.value)
            unit_prices.append(ctx.fx.convert(Money(total / max(1, o.bundle_qty), o.currency), market.currency).amount)
            evidence_ids.append(o.evidence_id)
        except FxMissing:
            missing.append(f"câmbio {o.currency}->{market.currency}")
    if stale:
        missing.append(f"{stale} oferta(s) de concorrente vencidas (> {ttl.competitors_hours}h) ignoradas no preço sugerido")
    price_basis: str | None = None
    price_final: Money | None = None
    if unit_prices:
        price_final = Money(Decimal(statistics.median(unit_prices)), market.currency)
        price_basis = "competitor_median"
    elif product_cost is not None and shipping_cost is not None:
        try:
            landed_usd = ctx.fx.convert(product_cost, "USD").amount + ctx.fx.convert(shipping_cost, "USD").amount
            p_usd = min(max(landed_usd * cfg.assumed_markup, cfg.price_min_usd), cfg.price_max_usd)
            price_final = ctx.fx.convert(Money(p_usd, "USD"), market.currency)
            price_basis = "markup_assumed"
            missing.append("preço de concorrentes (preço sugerido é hipótese por markup)")
        except FxMissing:
            missing.append(f"câmbio USD->{market.currency}")

    # ---------------- finanças
    def pct(key: str, m: str = "*") -> Decimal:
        a = _assumption(ctx, m, key)
        return a.value if a else Decimal(0)  # type: ignore[return-value]

    gateway = Fee(pct=gw.value if gw else Decimal(0),  # type: ignore[arg-type]
                  fixed=Money(gw_fixed_a.value, gw_fixed_a.currency or "USD") if gw_fixed_a else None)
    seller_tax = None
    stp = _assumption(ctx, market_code, "seller_borne_tax_pct")
    if stp and price_final is not None:
        seller_tax = price_final.times(stp.value)  # type: ignore[arg-type]
    fixed_month = cfg.fixed_costs_month_brl
    if fixed_month is None:
        missing.append("custos fixos mensais (fixed_costs_month_brl)")
    base_input = dict(
        price_final=price_final, product_cost=product_cost, shipping_cost=shipping_cost,
        collected_tax_rate=tax.value if tax else None, seller_borne_taxes=seller_tax, gateway=gateway,
        platform=Fee(pct=pct("platform_fee_pct")), fx_spread_pct=pct("fx_spread_pct"),
        loss_provision_pct=pct("loss_provision_pct"), margin_target=cfg.margin_target,
        fixed_costs_period_brl=fixed_month or Decimal(0), target_profit_brl=cfg.target_profit_brl,
    )
    organic = calculate_scenario(ScenarioInput(**base_input, cac=Money(Decimal(0), "USD")), ctx.fx)
    scenarios: dict[str, Any] = {"organic": organic.to_dict()}
    cac_a = _assumption(ctx, "*", "cac_usd")
    cpc_a, cvr_a = _assumption(ctx, "*", "cpc_usd"), _assumption(ctx, "*", "conversion_rate")
    paid_cac: Money | None = None
    if cac_a:
        paid_cac = Money(cac_a.value, cac_a.currency or "USD")  # type: ignore[arg-type]
    elif cpc_a and cvr_a and cvr_a.value and cvr_a.value > 0:
        paid_cac = Money(cpc_a.value / cvr_a.value, cpc_a.currency or "USD")  # type: ignore[operator]
    if paid_cac is not None:
        scenarios["paid_base"] = calculate_scenario(ScenarioInput(**base_input, cac=paid_cac), ctx.fx).to_dict()
        scenarios["paid_pessimistic"] = calculate_scenario(
            ScenarioInput(**base_input, cac=paid_cac.times(Decimal("1.5"))), ctx.fx).to_dict()
        scenarios["paid_optimistic"] = calculate_scenario(
            ScenarioInput(**base_input, cac=paid_cac.times(Decimal("0.7"))), ctx.fx).to_dict()
    else:
        scenarios["paid_base"] = None
        scenarios["paid_note"] = "CAC desconhecido: informe cac_usd ou cpc_usd + conversion_rate (hipóteses)."
    stress_in = dict(base_input, loss_provision_pct=(base_input["loss_provision_pct"] * 2) or Decimal("0.10"))
    scenarios["stress_returns"] = calculate_scenario(ScenarioInput(**stress_in, cac=Money(Decimal(0), "USD")),
                                                     ctx.fx).to_dict()

    ov = organic.values
    margin = ov.get("margem_pre_ads")
    contrib = ov.get("contribuicao_pre_ads")
    landed_usd_v: Decimal | None = None
    cash_upfront_brl: Decimal | None = None
    capacity: int | None = None
    if product_cost is not None and shipping_cost is not None:
        try:
            landed_usd_v = ctx.fx.convert(product_cost, "USD").amount + ctx.fx.convert(shipping_cost, "USD").amount
            cash_upfront_brl = ctx.fx.convert(Money(landed_usd_v, "USD"), "BRL").amount
            capacity = simultaneous_capacity(cfg.available_capital_brl, cash_upfront_brl)
        except FxMissing:
            missing.append("câmbio USD->BRL")

    delivery_max: int | None = None
    if quote and quote.days_max is not None:
        delivery_max = quote.days_max + (quote.processing_days or 0)
        if quote.processing_days is None:
            missing.append("prazo de processamento do fornecedor")

    # ---------------- dimensões
    dims: dict[str, DimensionScore] = {}
    fin_quality = [q for q in (_quality(price_ev), _quality(_ev(db, ctx, quote.evidence_id) if quote else None),
                               _assumption_quality(ctx, tax), _assumption_quality(ctx, gw),
                               Decimal(100) if price_basis == "competitor_median" else QUALITY_BY_EVIDENCE["assumed"])]
    fin_fresh = min(
        freshness_score(_age_h(price_ev.observed_at or price_ev.collected_at) if price_ev else Decimal(10**6),
                        Decimal(ttl.price_hours)),
        freshness_score(_age_h(quote.collected_at) if quote else Decimal(10**6), Decimal(ttl.shipping_hours)),
    )
    if margin is not None:
        m_score = interpolate(margin, MARGIN_POINTS)  # type: ignore[arg-type]
        c_score = interpolate(Decimal(capacity), CAPACITY_POINTS) if capacity is not None else m_score
        dims["profitability"] = DimensionScore(
            "profitability", m_score * Decimal("0.7") + c_score * Decimal("0.3"),
            quality=sum(fin_quality) / len(fin_quality), freshness=fin_fresh, comparability=Decimal(100),
            explanation=f"margem pré-ads {margin:.1%} (orgânico); capacidade {capacity} pedidos simultâneos",
            inputs={"margin_pre_ads": str(margin), "capacity_orders": capacity, "price_basis": price_basis},
        )
    else:
        dims["profitability"] = DimensionScore("profitability", None, explanation="dados financeiros incompletos")

    # demanda: maior termo (sem somar termos sobrepostos)
    sigs = list(db.scalars(select(MarketSignal).where(MarketSignal.product_id == product.id,
                                                      MarketSignal.market == market_code,
                                                      MarketSignal.metric == "kp_avg_monthly_searches")))
    if sigs:
        def kp_age_h(sig: MarketSignal) -> Decimal:
            # relatório antigo importado hoje continua antigo: idade pelo fim do período do relatório
            if sig.period_end:
                return _day_end_age_h(sig.period_end)
            sev = _ev(db, ctx, sig.evidence_id)
            return _age_h(sev.collected_at if sev else None)

        # o maior termo é escolhido entre os relatórios vigentes; só sem nenhum vigente cai no antigo (e vence)
        fresh = [sg for sg in sigs if kp_age_h(sg) <= ttl.keywords_hours]
        top = max(fresh or sigs, key=lambda sg: sg.value or Decimal(0))
        ev = _ev(db, ctx, top.evidence_id)
        evidence_ids.append(top.evidence_id)
        sample = ctx.demand_samples.get(("kp_avg_monthly_searches", market_code), [])
        if len(sample) >= MIN_PERCENTILE_SAMPLE:
            d_score, method = percentile_rank(top.value, sample), f"percentil em amostra comparável (n={len(sample)})"  # type: ignore[arg-type]
        else:
            d_score, method = interpolate(top.value, SEARCH_VOLUME_POINTS), "limiares absolutos (amostra pequena)"  # type: ignore[arg-type]
        dims["demand"] = DimensionScore(
            "demand", d_score, quality=_quality(ev),
            freshness=freshness_score(_age_h(ev.collected_at if ev else None), Decimal(ttl.keywords_hours)),
            comparability=Decimal(100) if len(sample) >= MIN_PERCENTILE_SAMPLE else Decimal(70),
            evidence_ids=[top.evidence_id],
            explanation=f"{top.value} buscas/mês estimadas para '{top.term}' ({method}). Buscas ≠ vendas.",
            inputs={"term": top.term, "value": str(top.value), "period": f"{top.period_start}..{top.period_end}"})
        if not fresh:
            essentials["demand"] = "expired"
            missing.append(f"demanda (Keyword Planner) em {market_code} vencida (> {ttl.keywords_hours}h): reimportar")
        else:
            essentials["demand"] = "ok"
    else:
        dims["demand"] = DimensionScore("demand", None, explanation="sem sinal de demanda importado para o mercado")
        essentials["demand"] = "missing"
        missing.append(f"demanda (Keyword Planner) em {market_code}")

    # crescimento
    tps = list(db.scalars(select(TrendPoint).where(TrendPoint.product_id == product.id,
                                                   TrendPoint.market == market_code)))
    if tps:
        series: dict[tuple[str, str], list[TrendPoint]] = defaultdict(list)
        for tp in tps:
            series[(tp.term, tp.query_id)].append(tp)
        (term, qid), pts = max(series.items(), key=lambda kv: len(kv[1]))
        g, note = growth_28d(pts)
        ev = _ev(db, ctx, pts[0].evidence_id)
        evidence_ids.append(pts[0].evidence_id)
        if g is not None:
            dims["growth"] = DimensionScore(
                "growth", interpolate(g, GROWTH_POINTS), quality=_quality(ev),
                freshness=freshness_score(_trend_age_h(pts, ev), Decimal(ttl.trends_hours)),
                comparability=Decimal(100), evidence_ids=[pts[0].evidence_id],
                explanation=f"interesse relativo '{term}' 28d vs 28d anteriores: {g:+.0%} (Trends, não vendas)",
                inputs={"growth": str(g), "query_id": qid})
        else:
            dims["growth"] = DimensionScore("growth", None, explanation=f"Trends: {note}")
    else:
        dims["growth"] = DimensionScore("growth", None, explanation="sem série Trends importada")

    # concorrência: não premiar baixa concorrência sem demanda conhecida
    if dims["demand"].score is not None and offers is not None:
        offer_evs = [_ev(db, ctx, o.evidence_id) for o in offers]
        dims["competition"] = DimensionScore(
            "competition", competition_rubric(len(offers)),
            quality=(sum(_quality(e) for e in offer_evs) / len(offer_evs)) if offer_evs else Decimal(50),
            freshness=min((freshness_score(_age_h(o.observed_at), Decimal(ttl.competitors_hours)) for o in offers),
                          default=Decimal(50)),
            comparability=Decimal(50), explanation=f"{len(offers)} ofertas comparáveis registradas (rubrica v1)",
            inputs={"offers": len(offers)})
    else:
        dims["competition"] = DimensionScore("competition", None,
                                             explanation="não avaliada sem demanda conhecida")

    # logística
    if quote and delivery_max is not None:
        parts = [(Decimal("0.6"), interpolate(Decimal(delivery_max), DELIVERY_POINTS))]
        if quote.tracking is not None:
            parts.append((Decimal("0.2"), Decimal(100) if quote.tracking else Decimal(0)))
        if stock_qty is not None:
            parts.append((Decimal("0.2"), Decimal(100) if stock_qty >= 50 else Decimal(50) if stock_qty > 0 else Decimal(0)))
        wsum = sum(w for w, _ in parts)
        q_ev = _ev(db, ctx, quote.evidence_id)
        dims["logistics"] = DimensionScore(
            "logistics", sum(w * s for w, s in parts) / wsum, quality=_quality(q_ev),
            freshness=freshness_score(_age_h(quote.collected_at), Decimal(ttl.shipping_hours)),
            comparability=Decimal(100), evidence_ids=[quote.evidence_id],
            explanation=f"{quote.method}: até {delivery_max} dias; rastreio={quote.tracking}; estoque={stock_qty}",
            inputs={"method": quote.method, "delivery_days_max": delivery_max})
    else:
        dims["logistics"] = DimensionScore("logistics", None, explanation="sem cotação de frete")

    # criativo
    ads = list(db.scalars(select(AdObservation).where(AdObservation.product_id == product.id)))
    ads_m = [a for a in ads if a.market in (None, market_code)]
    if ads_m:  # só anúncios do mercado-alvo (ou sem mercado) contam; outros mercados não dão cobertura
        dims["creative"] = DimensionScore(
            "creative", creative_rubric(len(ads_m)),
            quality=sum(_quality(_ev(db, ctx, a.evidence_id)) for a in ads_m) / len(ads_m), freshness=Decimal(70),
            comparability=Decimal(50), evidence_ids=[a.evidence_id for a in ads_m][:10],
            explanation=f"{len(ads_m)} anúncios públicos observados (anúncio ≠ venda)", inputs={"ads": len(ads_m)})
    else:
        dims["creative"] = DimensionScore("creative", None, explanation=(
            f"nenhum anúncio observado em {market_code} ({len(ads)} em outros mercados)" if ads
            else "nenhuma observação de anúncios importada"))

    # risco comercial (rubrica configurável, hipótese do operador)
    level = cfg.category_risk.get((product.category or "").strip().lower())
    if level:
        dims["risk"] = DimensionScore("risk", RISK_LEVEL_SCORE[level], quality=QUALITY_BY_EVIDENCE["assumed"],
                                      freshness=Decimal(100), comparability=Decimal(50),
                                      explanation=f"risco da categoria definido pelo operador: {level}")
    else:
        dims["risk"] = DimensionScore("risk", None, explanation="risco da categoria não classificado")

    # quality de tributos/taxas vem de CostAssumption; demo também conta
    for a in (tax, gw):
        if a is not None and a.evidence_type == "demo":
            ctx.demo_evidence_seen = True
    if ctx.demo_evidence_seen and not ctx.demo:
        blocked.append("evidência DEMO encontrada no ambiente real — excluída do ranking")
    weights = cfg.weights
    result = combine(dims, weights)
    status, reasons = evaluate_gates(GateInput(
        blocked_reasons=blocked, essentials=essentials, margin_pre_ads=margin,  # type: ignore[arg-type]
        margin_target=cfg.margin_target, capacity_orders=capacity, landed_cost_usd=landed_usd_v,
        cost_ceiling_usd=cfg.cost_ceiling_usd, delivery_days_max=delivery_max,
        delivery_target_days=cfg.delivery_target_days, confidence=result.confidence,
        min_confidence=cfg.min_confidence, extra_not_viable=extra_not_viable))
    if landed_usd_v is not None and cfg.target_cost_usd < landed_usd_v <= cfg.cost_ceiling_usd:
        reasons.append(f"custo acima do alvo US$ {cfg.target_cost_usd} (dentro do teto; exceção exige decisão humana)")

    return {
        "product_id": product.id, "variant_id": variant.id, "listing_id": listing.id, "market": market_code,
        "status": status, "status_reasons": reasons, "score": result, "price_final": price_final,
        "price_basis": price_basis, "landed_cost_usd": landed_usd_v, "contribution_pre_ads": contrib,
        "margin_pre_ads": margin, "delivery_days_max": delivery_max, "cash_upfront_brl": cash_upfront_brl,
        "finance": {"scenarios": scenarios, "capacity_orders": capacity,
                    "available_capital_brl": str(cfg.available_capital_brl),
                    "capacity_alert": ("Não aceitar mais pedidos simultâneos que a capacidade até confirmar saldo."
                                       if capacity is not None else None),
                    "essentials": essentials, "demo": demo},
        "missing": sorted(set(missing)), "evidence_ids": sorted({e for e in evidence_ids if e}),
    }
