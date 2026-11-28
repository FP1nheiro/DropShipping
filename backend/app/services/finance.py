"""Motor financeiro determinístico (seção 8 da especificação).

Regras:
- Somente Decimal; cada valor tem moeda explícita (Money).
- Todos os cálculos por pedido ocorrem numa única moeda de cálculo (`calc_currency`).
- Dado obrigatório ausente => resultado `None` com motivo; nunca zero silencioso.
- Denominador <= 0 => `None` com flag de inviabilidade/indefinição; nunca zero nem infinito.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_FLOOR, Decimal

from app.core.money import D, Money, MoneyError, q2

ZERO = Decimal(0)
ONE = Decimal(1)


class FxMissing(MoneyError):
    pass


@dataclass(frozen=True)
class FxQuote:
    base: str
    quote: str
    rate: Decimal  # 1 base = rate quote
    rate_date: date | None = None
    source: str = "unknown"
    evidence_type: str = "observed"


@dataclass
class FxTable:
    """Tabela de câmbio de referência. Suporta inversa e cruzamento via USD ou BRL."""

    quotes: dict[tuple[str, str], FxQuote] = field(default_factory=dict)

    def add(self, q: FxQuote) -> None:
        if q.rate <= 0:
            raise MoneyError("taxa de câmbio deve ser positiva")
        self.quotes[(q.base, q.quote)] = q

    def _direct(self, base: str, quote: str) -> Decimal | None:
        if base == quote:
            return ONE
        if (base, quote) in self.quotes:
            return self.quotes[(base, quote)].rate
        if (quote, base) in self.quotes:
            return ONE / self.quotes[(quote, base)].rate
        return None

    def rate(self, base: str, quote: str) -> Decimal:
        direct = self._direct(base, quote)
        if direct is not None:
            return direct
        for pivot in ("USD", "BRL"):
            a, b = self._direct(base, pivot), self._direct(pivot, quote)
            if a is not None and b is not None:
                return a * b
        raise FxMissing(f"sem taxa de câmbio {base}->{quote}")

    def convert(self, m: Money, to: str) -> Money:
        return Money(m.amount * self.rate(m.currency, to), to)


@dataclass(frozen=True)
class Fee:
    """Taxa composta: percentual sobre uma base + valor fixo por pedido."""

    pct: Decimal = ZERO  # fração decimal (0.035 = 3,5%)
    fixed: Money | None = None


@dataclass
class ScenarioInput:
    price_final: Money | None  # preço pago pelo cliente (moeda local), incluindo tributos cobrados
    product_cost: Money | None
    shipping_cost: Money | None
    collected_tax_rate: Decimal | None = None  # IVA/GST embutido no preço e a recolher (fração)
    seller_borne_taxes: Money | None = None  # tributos suportados pelo vendedor (ex.: DDP)
    gateway: Fee | None = None  # sobre preco_final
    platform: Fee | None = None  # sobre preco_final
    fx_spread_pct: Decimal = ZERO  # spread efetivo sobre a receita convertida (não duplicar se gateway já cobra)
    loss_provision_pct: Decimal = ZERO  # devoluções/reembolsos/chargebacks (fração do preço)
    other_variable: Money | None = None
    cac: Money | None = None  # custo de aquisição por pedido; None = desconhecido
    margin_target: Decimal = Decimal("0.25")
    fixed_costs_period_brl: Decimal = ZERO
    period_taxes_brl: Decimal = ZERO
    target_profit_brl: Decimal = Decimal(2000)
    expected_orders_for_allocation: int | None = None  # aloca fixos por pedido no CAC_max_meta


@dataclass
class ScenarioResult:
    calc_currency: str
    values: dict[str, Decimal | int | None]
    flags: list[str]
    missing: list[str]

    def to_dict(self) -> dict:
        out: dict[str, object] = {}
        for k, v in self.values.items():
            out[k] = None if v is None else (str(q2(v)) if isinstance(v, Decimal) else v)
        return {"calc_currency": self.calc_currency, "values": out, "flags": self.flags, "missing": self.missing}


def _conv(fx: FxTable, m: Money | None, to: str) -> Decimal | None:
    return None if m is None else fx.convert(m, to).amount


def calculate_scenario(inp: ScenarioInput, fx: FxTable, calc_currency: str = "USD") -> ScenarioResult:
    flags: list[str] = []
    missing: list[str] = []
    v: dict[str, Decimal | int | None] = {}

    def need(name: str, m: Money | None) -> Decimal | None:
        if m is None:
            missing.append(name)
            return None
        try:
            return fx.convert(m, calc_currency).amount
        except FxMissing:
            missing.append(f"fx:{m.currency}->{calc_currency}")
            return None

    def need_opt(name: str, m: Money | None) -> Decimal | None:
        """Custo opcional: ausente = 0; presente sem câmbio = dado obrigatório ausente (nunca zera em silêncio)."""
        if m is None:
            return ZERO
        try:
            return fx.convert(m, calc_currency).amount
        except FxMissing:
            missing.append(f"fx:{m.currency}->{calc_currency} ({name})")
            return None

    gw_fixed = need_opt("taxa_fixa_gateway", inp.gateway.fixed if inp.gateway else None)
    pl_fixed = need_opt("taxa_fixa_plataforma", inp.platform.fixed if inp.platform else None)
    seller_tax_conv = need_opt("tributos_vendedor", inp.seller_borne_taxes)
    other_conv = need_opt("outros_variaveis", inp.other_variable)
    optional_ok = None not in (gw_fixed, pl_fixed, seller_tax_conv, other_conv)

    price = need("preco_final", inp.price_final)
    product = need("custo_produto", inp.product_cost)
    shipping = need("frete", inp.shipping_cost)
    if inp.collected_tax_rate is None:
        missing.append("tributo_cobrado_do_cliente")

    try:
        brl_rate = fx.rate(calc_currency, "BRL")
    except FxMissing:
        brl_rate = None
        missing.append(f"fx:{calc_currency}->BRL")

    if price is not None and price <= 0:
        flags.append("preco_invalido")
        price = None

    if None in (price, product, shipping) or inp.collected_tax_rate is None or not optional_ok:
        v.update(dict.fromkeys(
            ["receita_liquida_tributos", "custo_variavel_sem_ads", "contribuicao_pre_ads",
             "contribuicao_pos_ads", "margem_pre_ads", "margem_pos_ads", "cac_equilibrio_variavel",
             "cac_max_meta", "roas_equilibrio_variavel", "roas_meta", "contribuicao_pos_ads_brl",
             "pedidos_meta"]))
        return ScenarioResult(calc_currency, v, flags + ["dados_obrigatorios_ausentes"], missing)

    assert price is not None and product is not None and shipping is not None
    rate = inp.collected_tax_rate
    collected_tax = price * rate / (ONE + rate)  # tributo embutido no preço final
    receita_liq = price - collected_tax

    gateway = (price * inp.gateway.pct + gw_fixed) if inp.gateway else ZERO  # type: ignore[operator]
    platform = (price * inp.platform.pct + pl_fixed) if inp.platform else ZERO  # type: ignore[operator]
    fx_cost = receita_liq * inp.fx_spread_pct
    seller_tax = seller_tax_conv or ZERO
    provision = price * inp.loss_provision_pct
    other = other_conv or ZERO

    custo_var = product + shipping + seller_tax + gateway + platform + fx_cost + provision + other
    contrib_pre = receita_liq - custo_var
    v["receita_liquida_tributos"] = receita_liq
    v["tributos_cobrados_a_recolher"] = collected_tax
    v["custo_variavel_sem_ads"] = custo_var
    v["contribuicao_pre_ads"] = contrib_pre
    v["margem_pre_ads"] = contrib_pre / price
    v["custo_antecipado_por_pedido"] = product + shipping

    fixed_alloc = ZERO
    if inp.expected_orders_for_allocation and brl_rate:
        fixed_alloc = (inp.fixed_costs_period_brl / brl_rate) / inp.expected_orders_for_allocation
    v["cac_equilibrio_variavel"] = contrib_pre if contrib_pre > 0 else None
    cac_max = contrib_pre - price * inp.margin_target - fixed_alloc
    v["cac_max_meta"] = cac_max if cac_max > 0 else None
    if contrib_pre <= 0:
        flags.append("inviavel_contribuicao_nao_positiva")
    if cac_max <= 0:
        flags.append("meta_de_margem_inatingivel_com_ads")
    v["roas_equilibrio_variavel"] = price / contrib_pre if contrib_pre > 0 else None
    v["roas_meta"] = price / cac_max if cac_max > 0 else None

    cac: Decimal | None = None
    if inp.cac is None:
        missing.append("cac")
    else:
        try:
            cac = _conv(fx, inp.cac, calc_currency)
        except FxMissing:
            # CAC em moeda sem câmbio: métricas pré-ads ficam; pós-ads ausentes (nunca 500 nem zero)
            missing.append(f"fx:{inp.cac.currency}->{calc_currency} (cac)")
    if cac is None:
        v["contribuicao_pos_ads"] = None
        v["margem_pos_ads"] = None
        v["contribuicao_pos_ads_brl"] = None
        v["pedidos_meta"] = None
        return ScenarioResult(calc_currency, v, flags, missing)
    contrib_pos = contrib_pre - cac
    v["contribuicao_pos_ads"] = contrib_pos
    v["margem_pos_ads"] = contrib_pos / price
    if brl_rate is None:
        v["contribuicao_pos_ads_brl"] = None
        v["pedidos_meta"] = None
        return ScenarioResult(calc_currency, v, flags, missing)
    contrib_pos_brl = contrib_pos * brl_rate
    v["contribuicao_pos_ads_brl"] = contrib_pos_brl
    if contrib_pos_brl <= 0:
        v["pedidos_meta"] = None
        flags.append("pedidos_meta_indefinido")
    else:
        numer = inp.target_profit_brl + inp.fixed_costs_period_brl + inp.period_taxes_brl
        v["pedidos_meta"] = math.ceil(numer / contrib_pos_brl)
    return ScenarioResult(calc_currency, v, flags, missing)


def period_result(contrib_pos_ads_brl: Decimal, orders: int, price_brl: Decimal, fixed_brl: Decimal,
                  period_taxes_brl: Decimal = ZERO) -> dict[str, Decimal | None]:
    """resultado_periodo e margem_periodo (fórmula da seção 8)."""
    resultado = orders * contrib_pos_ads_brl - fixed_brl - period_taxes_brl
    faturamento = orders * price_brl
    margem = resultado / faturamento if faturamento > 0 else None
    return {"faturamento_brl": faturamento, "resultado_periodo_brl": resultado, "margem_periodo": margem}


def cpa_from_cpc(cpc: Money, conversion_rate: Decimal) -> Money | None:
    """CPA_estimado_por_CPC = CPC / taxa_conversao_decimal. Taxa <= 0 => indefinido."""
    if conversion_rate <= 0:
        return None
    return Money(cpc.amount / conversion_rate, cpc.currency)


def simultaneous_capacity(capital_brl: Decimal, upfront_per_order_brl: Decimal) -> int | None:
    """floor(capital_disponivel / desembolso_antecipado_por_pedido)."""
    if upfront_per_order_brl <= 0:
        return None
    return int((D(capital_brl) / D(upfront_per_order_brl)).to_integral_value(rounding=ROUND_FLOOR))


@dataclass
class CashFlowInput:
    capital_brl: Decimal
    orders_per_day: int
    days: int
    upfront_per_order_brl: Decimal  # produto + frete pagos ao fornecedor no pedido
    ad_spend_per_order_brl: Decimal  # pago antes do repasse
    net_receipt_per_order_brl: Decimal  # repasse após taxas do gateway
    payout_hold_days: int  # retenção do gateway (configurável, não presumida)
    refund_reserve_pct: Decimal = ZERO
    fixed_costs_daily_brl: Decimal = ZERO


def project_cash(inp: CashFlowInput) -> dict:
    """Projeção diária de saldo em BRL. Lucro contábil não é saldo disponível."""
    if inp.days < 1 or inp.days > 365:
        raise ValueError("days deve estar entre 1 e 365")
    if inp.orders_per_day < 0 or inp.payout_hold_days < 0:
        raise ValueError("valores negativos inválidos")
    for name in ("capital_brl", "upfront_per_order_brl", "ad_spend_per_order_brl", "net_receipt_per_order_brl",
                 "fixed_costs_daily_brl"):
        if D(getattr(inp, name)) < 0:
            raise ValueError(f"{name} não pode ser negativo")
    if not (ZERO <= D(inp.refund_reserve_pct) < ONE):
        raise ValueError("refund_reserve_pct deve ser fração entre 0 e 1")
    balance = D(inp.capital_brl)
    peak_need = ZERO
    min_balance = balance
    daily: list[dict[str, str | int]] = []
    first_negative: int | None = None
    for day in range(inp.days):
        out = inp.orders_per_day * (inp.upfront_per_order_brl + inp.ad_spend_per_order_brl) + inp.fixed_costs_daily_brl
        inflow = ZERO
        if day >= inp.payout_hold_days:
            inflow = inp.orders_per_day * inp.net_receipt_per_order_brl * (ONE - inp.refund_reserve_pct)
        balance = balance - out + inflow
        if balance < min_balance:
            min_balance = balance
        if balance < 0 and first_negative is None:
            first_negative = day
        peak_need = max(peak_need, D(inp.capital_brl) - balance)
        daily.append({"day": day, "outflow": str(q2(out)), "inflow": str(q2(inflow)), "balance": str(q2(balance))})
    return {
        "daily": daily,
        "min_balance_brl": str(q2(min_balance)),
        "peak_cash_need_brl": str(q2(peak_need)),
        "first_negative_day": first_negative,
        "alert": (
            "Saldo negativo projetado: não aceitar este volume até confirmar saldo e prazos de repasse."
            if first_negative is not None else None
        ),
    }
