from decimal import Decimal

import pytest

from app.services.scoring import (
    DEFAULT_WEIGHTS,
    DELIVERY_POINTS,
    GROWTH_POINTS,
    MARGIN_POINTS,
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

D = Decimal


@pytest.mark.parametrize("x,expected", [("0", 0), ("0.10", 25), ("0.15", "42.5"), ("0.30", 85), ("0.5", 100), ("-0.2", 0)])
def test_margin_interpolation(x, expected):
    assert interpolate(D(x), MARGIN_POINTS) == D(expected)


@pytest.mark.parametrize("x,expected", [(3, 100), (5, 100), (10, 80), (20, 20), (30, 0)])
def test_delivery_interpolation(x, expected):
    assert interpolate(D(x), DELIVERY_POINTS) == D(expected)


def test_growth_interpolation():
    assert interpolate(D("-0.5"), GROWTH_POINTS) == 0
    assert interpolate(D("0.25"), GROWTH_POINTS) == 75


def dim(name, score, q=100, f=100, c=100):
    return DimensionScore(name, None if score is None else D(score), D(q), D(f), D(c))


def test_full_coverage():
    dims = {k: dim(k, 80) for k in DEFAULT_WEIGHTS}
    r = combine(dims)
    assert r.score_observed == 80 and r.coverage == 1 and r.confidence == 100 and r.score_adjusted == 80


def test_partial_coverage_scores_only_available_weights():
    dims = {k: dim(k, None) for k in DEFAULT_WEIGHTS}
    dims["profitability"] = dim("profitability", 60)
    dims["logistics"] = dim("logistics", 90)
    r = combine(dims)
    assert r.coverage == D(35) / D(100)
    assert r.score_observed == (D(25) * 60 + D(10) * 90) / D(35)
    # 0.4*35 + 0.25*100 + 0.2*100 + 0.15*100 = 74
    assert r.confidence == D(74)


def test_no_data_returns_null_score():
    r = combine({k: dim(k, None) for k in DEFAULT_WEIGHTS})
    assert r.score_observed is None and r.score_adjusted is None and r.confidence == 0


def test_assumed_quality_lowers_confidence():
    hi = combine({k: dim(k, 70) for k in DEFAULT_WEIGHTS})
    lo = combine({k: dim(k, 70, q=30) for k in DEFAULT_WEIGHTS})
    assert lo.confidence < hi.confidence and lo.score_observed == hi.score_observed


def test_weights_validated():
    with pytest.raises(ValueError):
        combine({}, {"demand": D(1)})


def test_percentile_ties():
    assert percentile_rank(D(5), [D(1), D(5), D(5), D(9)]) == D(50)


def test_freshness():
    assert freshness_score(D(10), D(24)) == 100
    assert freshness_score(D(48), D(24)) == 50
    assert freshness_score(D(100), D(24)) == 0


def test_rubrics():
    assert creative_rubric(0) == 25 and creative_rubric(12) == 100
    assert competition_rubric(1) == 85 and competition_rubric(20) == 20


def gate(**over):
    base = dict(blocked_reasons=[], essentials={k: "ok" for k in
                ("product_cost", "shipping", "stock", "payment_fees", "taxes", "demand")},
                margin_pre_ads=D("0.40"), margin_target=D("0.25"), capacity_orders=6,
                landed_cost_usd=D(6), cost_ceiling_usd=D(8), delivery_days_max=9, delivery_target_days=10,
                confidence=D(80))
    base.update(over)
    return GateInput(**base)


def test_gate_review_ready():
    assert evaluate_gates(gate())[0] == "review_ready"


def test_gate_blocked_precedes_everything():
    assert evaluate_gates(gate(blocked_reasons=["categoria proibida"], margin_pre_ads=D(-1)))[0] == "blocked"


def test_gate_not_viable_negative_margin_or_capital():
    assert evaluate_gates(gate(margin_pre_ads=D("-0.1")))[0] == "not_viable"
    assert evaluate_gates(gate(capacity_orders=0))[0] == "not_viable"
    assert evaluate_gates(gate(landed_cost_usd=D("8.01")))[0] == "not_viable"


def test_gate_unknown_demand_never_auto_approved():
    ess = {k: "ok" for k in ("product_cost", "shipping", "stock", "payment_fees", "taxes")}
    status, reasons = evaluate_gates(gate(essentials=ess, confidence=D(99)))
    assert status == "needs_evidence" and any("demand" in r for r in reasons)


def test_gate_expired_shipping():
    ess = {k: "ok" for k in ("product_cost", "stock", "payment_fees", "taxes", "demand")} | {"shipping": "expired"}
    assert evaluate_gates(gate(essentials=ess))[0] == "needs_evidence"


def test_gate_low_confidence():
    assert evaluate_gates(gate(confidence=D(69)))[0] == "needs_evidence"


def test_gate_below_target():
    assert evaluate_gates(gate(margin_pre_ads=D("0.10")))[0] == "below_target"
    assert evaluate_gates(gate(delivery_days_max=14))[0] == "below_target"


def test_gate_unknown_capacity_is_missing_evidence_not_pass():
    status, reasons = evaluate_gates(gate(capacity_orders=None))
    assert status == "needs_evidence" and any("capacidade de caixa" in r for r in reasons)


def test_future_source_time_has_unknown_age_not_zero():
    from datetime import timedelta

    from app.services.analysis import UNKNOWN_AGE_H, _age_h, _day_end_age_h, _now

    assert _age_h(_now() + timedelta(days=3)) == UNKNOWN_AGE_H
    assert _age_h(_now() + timedelta(minutes=1)) == 0  # tolerância de relógio
    assert _day_end_age_h(_now().date() + timedelta(days=1)) == UNKNOWN_AGE_H
    assert _day_end_age_h(_now().date()) == 0


def test_gate_requires_calculable_margin():
    """Margem None (ex.: tarifa fixa sem câmbio) não pode virar review_ready."""
    status, reasons = evaluate_gates(gate(margin_pre_ads=None))
    assert status == "needs_evidence" and any("margem pré-ads não calculável" in r for r in reasons)
