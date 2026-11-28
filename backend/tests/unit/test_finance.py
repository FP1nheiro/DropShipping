from decimal import Decimal

import pytest

from app.core.money import D, Money, MoneyError, parse_decimal_locale
from app.services.finance import (
    CashFlowInput,
    Fee,
    FxMissing,
    FxQuote,
    FxTable,
    ScenarioInput,
    calculate_scenario,
    cpa_from_cpc,
    period_result,
    project_cash,
    simultaneous_capacity,
)


def usd(x):
    return Money(Decimal(str(x)), "USD")


@pytest.fixture
def fx():
    t = FxTable()
    t.add(FxQuote("USD", "BRL", Decimal("5.50"), source="fixture"))
    t.add(FxQuote("EUR", "BRL", Decimal("6.00"), source="fixture"))
    return t


def spec_example(**over):
    base = dict(
        price_final=usd(30), product_cost=usd(4), shipping_cost=usd(4), collected_tax_rate=Decimal(0),
        gateway=Fee(fixed=usd(3)), other_variable=usd(3), cac=usd(6),
        fixed_costs_period_brl=Decimal(100), target_profit_brl=Decimal(2000),
    )
    base.update(over)
    return ScenarioInput(**base)


def test_spec_section8_synthetic_example(fx):
    r = calculate_scenario(spec_example(), fx)
    v = r.values
    assert v["contribuicao_pre_ads"] == Decimal(16)
    assert v["contribuicao_pos_ads"] == Decimal(10)
    assert v["contribuicao_pos_ads_brl"] == Decimal("55.00")
    assert v["pedidos_meta"] == 39
    pr = period_result(v["contribuicao_pos_ads_brl"], 100, Decimal(30) * Decimal("5.50"), Decimal(100))
    assert pr["faturamento_brl"] == Decimal("16500.00")
    assert pr["resultado_periodo_brl"] == Decimal("5400.00")
    assert not r.missing


def test_cac_max_and_roas(fx):
    v = calculate_scenario(spec_example(), fx).values
    assert v["cac_equilibrio_variavel"] == Decimal(16)
    # 16 - 30*0.25 = 8.5
    assert v["cac_max_meta"] == Decimal("8.5")
    assert v["roas_equilibrio_variavel"] == Decimal(30) / Decimal(16)
    assert v["roas_meta"] == Decimal(30) / Decimal("8.5")


def test_tax_included_in_price_not_double_counted(fx):
    r = calculate_scenario(spec_example(collected_tax_rate=Decimal("0.20"), gateway=None, other_variable=None,
                                        price_final=Money(Decimal(24), "EUR")), fx)
    # 24 EUR incl. 20% IVA => 4 EUR de tributo, receita líquida 20 EUR = 20*6/5.5 USD
    assert r.values["tributos_cobrados_a_recolher"].quantize(Decimal("0.0001")) == Decimal("4.3636")


def test_percentage_fees_and_fx_spread(fx):
    r = calculate_scenario(spec_example(gateway=Fee(pct=Decimal("0.10")), other_variable=None,
                                        fx_spread_pct=Decimal("0.02")), fx)
    # receita 30; gateway 3; spread 0.6; custos 4+4 => 30-11.6
    assert r.values["contribuicao_pre_ads"] == Decimal("18.4")


def test_loss_scenario_flags_unviable(fx):
    r = calculate_scenario(spec_example(product_cost=usd(25)), fx)
    assert r.values["contribuicao_pre_ads"] < 0
    assert "inviavel_contribuicao_nao_positiva" in r.flags
    assert r.values["roas_equilibrio_variavel"] is None
    assert r.values["cac_max_meta"] is None
    assert r.values["pedidos_meta"] is None


def test_missing_required_returns_none_not_zero(fx):
    r = calculate_scenario(spec_example(shipping_cost=None), fx)
    assert r.values["contribuicao_pre_ads"] is None
    assert "frete" in r.missing


def test_missing_tax_rate_is_missing(fx):
    r = calculate_scenario(spec_example(collected_tax_rate=None), fx)
    assert "tributo_cobrado_do_cliente" in r.missing
    assert r.values["margem_pre_ads"] is None


def test_unknown_cac_keeps_pre_ads_metrics(fx):
    r = calculate_scenario(spec_example(cac=None), fx)
    assert r.values["contribuicao_pre_ads"] == Decimal(16)
    assert r.values["contribuicao_pos_ads"] is None
    assert "cac" in r.missing


def test_missing_fx_reported(fx):
    r = calculate_scenario(spec_example(price_final=Money(Decimal(30), "GBP")), fx)
    assert any(m.startswith("fx:GBP") for m in r.missing)


def test_zero_price_invalid(fx):
    r = calculate_scenario(spec_example(price_final=usd(0)), fx)
    assert "preco_invalido" in r.flags and r.values["contribuicao_pre_ads"] is None


def test_fx_cross_and_inverse(fx):
    assert fx.rate("BRL", "USD") == Decimal(1) / Decimal("5.50")
    assert fx.rate("EUR", "USD") == Decimal(6) * (Decimal(1) / Decimal("5.50"))
    with pytest.raises(FxMissing):
        fx.rate("JPY", "USD")


def test_capacity_spec_example():
    assert simultaneous_capacity(Decimal(230), Decimal(6) * Decimal("5.50")) == 6
    assert simultaneous_capacity(Decimal(230), Decimal(0)) is None


def test_cpa_from_cpc():
    assert cpa_from_cpc(usd("0.50"), Decimal("0.02")).amount == Decimal(25)
    assert cpa_from_cpc(usd("0.50"), Decimal(0)) is None


def test_cash_projection_alerts_negative():
    res = project_cash(CashFlowInput(capital_brl=Decimal(230), orders_per_day=3, days=10,
                                     upfront_per_order_brl=Decimal(33), ad_spend_per_order_brl=Decimal(0),
                                     net_receipt_per_order_brl=Decimal(150), payout_hold_days=7))
    assert res["first_negative_day"] is not None and res["alert"]
    assert Decimal(res["peak_cash_need_brl"]) > Decimal(230)


def test_cash_projection_validates():
    with pytest.raises(ValueError):
        project_cash(CashFlowInput(Decimal(1), 1, 0, Decimal(1), Decimal(0), Decimal(1), 0))


def test_money_rejects_float_and_mixed_currency():
    with pytest.raises(MoneyError):
        D(0.1)
    with pytest.raises(MoneyError):
        usd(1) + Money(Decimal(1), "EUR")
    with pytest.raises(MoneyError):
        Money(Decimal(1), "XXX")


def test_locale_parsing():
    assert parse_decimal_locale("1.234,56") == Decimal("1234.56")
    assert parse_decimal_locale("1,234.56") == Decimal("1234.56")
    assert parse_decimal_locale("12,5") == Decimal("12.5")


def test_rounding_bankers():
    assert usd("2.345").rounded().amount == Decimal("2.34")
    assert usd("2.355").rounded().amount == Decimal("2.36")


def test_fixed_fee_without_fx_is_missing_not_crash(fx):
    """Taxa fixa em moeda sem câmbio: nunca derruba a execução nem vira zero em silêncio."""
    r = calculate_scenario(spec_example(gateway=Fee(fixed=Money(Decimal(50), "JPY"))), fx)
    assert "dados_obrigatorios_ausentes" in r.flags
    assert any("JPY" in m and "taxa_fixa_gateway" in m for m in r.missing)
    assert r.values["contribuicao_pre_ads"] is None


def test_cac_without_fx_is_missing_not_crash(fx):
    """CAC em moeda sem câmbio: pré-ads preservado, pós-ads ausente com motivo (nunca 500)."""
    r = calculate_scenario(spec_example(cac=Money(Decimal(500), "JPY")), fx)
    assert r.values["contribuicao_pre_ads"] == Decimal(16)
    assert r.values["contribuicao_pos_ads"] is None and r.values["pedidos_meta"] is None
    assert any(m.startswith("fx:JPY") and "cac" in m for m in r.missing)


@pytest.mark.parametrize("field,value", [
    ("capital_brl", Decimal(-1)), ("upfront_per_order_brl", Decimal(-1)), ("ad_spend_per_order_brl", Decimal(-5)),
    ("net_receipt_per_order_brl", Decimal(-1)), ("fixed_costs_daily_brl", Decimal(-1)),
    ("refund_reserve_pct", Decimal("-0.1")), ("refund_reserve_pct", Decimal(1)),
])
def test_cash_projection_rejects_inflating_inputs(field, value):
    """Gasto negativo ou reserva fora de 0–1 inflaria o saldo e esconderia o alerta de saldo negativo."""
    base = {"capital_brl": Decimal(300), "orders_per_day": 1, "days": 10, "upfront_per_order_brl": Decimal(50),
            "ad_spend_per_order_brl": Decimal(20), "net_receipt_per_order_brl": Decimal(90), "payout_hold_days": 7}
    project_cash(CashFlowInput(**base))
    with pytest.raises(ValueError):
        project_cash(CashFlowInput(**{**base, field: value}))
