"""Score comercial explicável (seção 9). Heurística versionada; NÃO é probabilidade de sucesso.

score_observado = soma(peso*nota) / soma(pesos disponíveis)
coverage        = soma(pesos disponíveis) / soma(pesos)
confidence      = 40%*cobertura + 25%*qualidade + 20%*atualidade + 15%*comparabilidade
score_ajustado  = score_observado * confidence / 100
"""

from __future__ import annotations

import bisect
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal

SCORING_VERSION = "score-v1.0"

DIMENSIONS = ("demand", "profitability", "growth", "competition", "logistics", "creative", "risk")

DEFAULT_WEIGHTS: dict[str, Decimal] = {
    "demand": Decimal(25), "profitability": Decimal(25), "growth": Decimal(15), "competition": Decimal(10),
    "logistics": Decimal(10), "creative": Decimal(10), "risk": Decimal(5),
}

# Pontos (x, nota) para interpolação linear com truncamento nos extremos.
MARGIN_POINTS = [(Decimal("0"), Decimal(0)), (Decimal("0.10"), Decimal(25)), (Decimal("0.20"), Decimal(60)),
                 (Decimal("0.30"), Decimal(85)), (Decimal("0.40"), Decimal(100))]
DELIVERY_POINTS = [(Decimal(5), Decimal(100)), (Decimal(10), Decimal(80)), (Decimal(15), Decimal(40)),
                   (Decimal(25), Decimal(0))]
GROWTH_POINTS = [(Decimal("-0.5"), Decimal(0)), (Decimal(0), Decimal(50)), (Decimal("0.5"), Decimal(100))]
# Buscas mensais estimadas (Keyword Planner) quando a amostra comparável é pequena (< MIN_PERCENTILE_SAMPLE).
SEARCH_VOLUME_POINTS = [(Decimal(0), Decimal(0)), (Decimal(100), Decimal(20)), (Decimal(1000), Decimal(50)),
                        (Decimal(10000), Decimal(80)), (Decimal(100000), Decimal(100))]
MIN_PERCENTILE_SAMPLE = 5

QUALITY_BY_EVIDENCE = {"observed": Decimal(100), "estimated": Decimal(70), "derived": Decimal(80),
                       "assumed": Decimal(30), "missing": Decimal(0), "demo": Decimal(0)}


def interpolate(x: Decimal, points: Sequence[tuple[Decimal, Decimal]]) -> Decimal:
    pts = sorted(points, key=lambda p: p[0])
    if x <= pts[0][0]:
        return pts[0][1]
    if x >= pts[-1][0]:
        return pts[-1][1]
    xs = [p[0] for p in pts]
    i = bisect.bisect_right(xs, x)
    (x0, y0), (x1, y1) = pts[i - 1], pts[i]
    return y0 + (y1 - y0) * (x - x0) / (x1 - x0)


def percentile_rank(value: Decimal, sample: Sequence[Decimal]) -> Decimal:
    """Percentil (0–100) com empates no ponto médio. Usar apenas em amostras comparáveis."""
    n = len(sample)
    if n == 0:
        raise ValueError("amostra vazia")
    below = sum(1 for s in sample if s < value)
    equal = sum(1 for s in sample if s == value)
    return Decimal(100) * (Decimal(below) + Decimal(equal) / 2) / Decimal(n)


@dataclass
class DimensionScore:
    name: str
    score: Decimal | None  # None = sem dado
    quality: Decimal = Decimal(0)
    freshness: Decimal = Decimal(0)
    comparability: Decimal = Decimal(0)
    evidence_ids: list[int] = field(default_factory=list)
    explanation: str = ""
    inputs: dict = field(default_factory=dict)


@dataclass
class ScoreResult:
    score_observed: Decimal | None
    coverage: Decimal  # 0–1
    confidence: Decimal  # 0–100
    score_adjusted: Decimal | None
    dimensions: dict[str, DimensionScore]
    weights: dict[str, Decimal]
    version: str = SCORING_VERSION

    def to_dict(self) -> dict:
        def s(d: Decimal | None) -> str | None:
            return None if d is None else str(d.quantize(Decimal("0.01")))

        return {
            "version": self.version,
            "score_observed": s(self.score_observed),
            "coverage": s(self.coverage),
            "confidence": s(self.confidence),
            "score_adjusted": s(self.score_adjusted),
            "weights": {k: str(v) for k, v in self.weights.items()},
            "dimensions": {
                k: {
                    "score": s(d.score), "weight": str(self.weights[k]), "quality": s(d.quality),
                    "freshness": s(d.freshness), "comparability": s(d.comparability),
                    "evidence_ids": d.evidence_ids, "explanation": d.explanation, "inputs": d.inputs,
                }
                for k, d in self.dimensions.items()
            },
        }


def combine(dimensions: dict[str, DimensionScore], weights: dict[str, Decimal] | None = None) -> ScoreResult:
    weights = weights or DEFAULT_WEIGHTS
    if set(weights) != set(DIMENSIONS):
        raise ValueError("pesos devem cobrir exatamente as dimensões definidas")
    if any(w < 0 for w in weights.values()) or sum(weights.values()) <= 0:
        raise ValueError("pesos inválidos")
    total_w = sum(weights.values())
    avail = {k: d for k, d in dimensions.items() if d.score is not None and weights[k] > 0}
    avail_w = sum((weights[k] for k in avail), Decimal(0))
    coverage = avail_w / total_w
    if not avail:
        return ScoreResult(None, Decimal(0), Decimal(0), None, dimensions, weights)

    def wavg(attr: str) -> Decimal:
        return sum((weights[k] * getattr(d, attr) for k, d in avail.items()), Decimal(0)) / avail_w

    observed = sum((weights[k] * d.score for k, d in avail.items()), Decimal(0)) / avail_w  # type: ignore[operator]
    confidence = (Decimal("0.40") * coverage * 100 + Decimal("0.25") * wavg("quality")
                  + Decimal("0.20") * wavg("freshness") + Decimal("0.15") * wavg("comparability"))
    adjusted = observed * confidence / 100
    return ScoreResult(observed, coverage, confidence, adjusted, dimensions, weights)


def freshness_score(age_hours: Decimal, ttl_hours: Decimal) -> Decimal:
    """100 até o TTL; decai linearmente até 0 em 3×TTL."""
    if ttl_hours <= 0:
        return Decimal(0)
    if age_hours <= ttl_hours:
        return Decimal(100)
    return max(Decimal(0), Decimal(100) * (3 * ttl_hours - age_hours) / (2 * ttl_hours))


def competition_rubric(offer_count: int) -> Decimal:
    """Rubrica v1 por número de ofertas comparáveis observadas (só usada se houver demanda)."""
    if offer_count <= 0:
        return Decimal(75)
    if offer_count <= 2:
        return Decimal(85)
    if offer_count <= 5:
        return Decimal(60)
    if offer_count <= 10:
        return Decimal(40)
    return Decimal(20)


def creative_rubric(ad_count: int) -> Decimal:
    """Rubrica 0/25/50/75/100 por anúncios públicos observados. Anúncio ≠ venda."""
    if ad_count <= 0:
        return Decimal(25)
    if ad_count <= 2:
        return Decimal(50)
    if ad_count <= 9:
        return Decimal(75)
    return Decimal(100)


RISK_LEVEL_SCORE = {"low": Decimal(100), "medium": Decimal(50), "high": Decimal(0)}


# ----------------------------- Gates -----------------------------

STATUSES = ("blocked", "not_viable", "needs_evidence", "below_target", "review_ready", "approved_for_test")
ESSENTIALS = ("product_cost", "shipping", "stock", "payment_fees", "taxes", "demand")


@dataclass
class GateInput:
    blocked_reasons: list[str]
    essentials: dict[str, str]  # nome -> ok | missing | expired | assumed
    margin_pre_ads: Decimal | None
    margin_target: Decimal
    capacity_orders: int | None
    landed_cost_usd: Decimal | None
    cost_ceiling_usd: Decimal
    delivery_days_max: int | None
    delivery_target_days: int
    confidence: Decimal
    min_confidence: Decimal = Decimal(70)
    extra_not_viable: list[str] = field(default_factory=list)


def evaluate_gates(g: GateInput) -> tuple[str, list[str]]:
    if g.blocked_reasons:
        return "blocked", list(g.blocked_reasons)
    reasons: list[str] = list(g.extra_not_viable)
    if g.margin_pre_ads is not None and g.margin_pre_ads <= 0:
        reasons.append("margem pré-ads não positiva")
    if g.capacity_orders is not None and g.capacity_orders < 1:
        reasons.append("capital disponível insuficiente para 1 pedido")
    if g.landed_cost_usd is not None and g.landed_cost_usd > g.cost_ceiling_usd:
        reasons.append(f"custo produto+frete US$ {g.landed_cost_usd:.2f} acima do teto US$ {g.cost_ceiling_usd}")
    if reasons:
        return "not_viable", reasons
    for name in ESSENTIALS:
        state = g.essentials.get(name, "missing")
        if state in ("missing", "expired"):
            reasons.append(f"evidência essencial {name}: {state}")
    if g.capacity_orders is None:
        reasons.append("capacidade de caixa desconhecida (sem câmbio USD/BRL ou custo antecipado)")
    if g.margin_pre_ads is None:
        # ex.: tarifa fixa do gateway em moeda sem câmbio vigente — sem margem não há como aprovar
        reasons.append("margem pré-ads não calculável (ver itens ausentes do cenário)")
    if reasons:
        return "needs_evidence", reasons
    if g.confidence < g.min_confidence:
        return "needs_evidence", [f"confiança {g.confidence:.0f} abaixo do mínimo {g.min_confidence}"]
    below: list[str] = []
    if g.margin_pre_ads is not None and g.margin_pre_ads < g.margin_target:
        below.append(f"margem {g.margin_pre_ads:.1%} abaixo da meta {g.margin_target:.0%}")
    if g.delivery_days_max is not None and g.delivery_days_max > g.delivery_target_days:
        below.append(f"prazo {g.delivery_days_max}d acima da meta {g.delivery_target_days}d")
    if below:
        return "below_target", below
    return "review_ready", ["meta de margem e caixa atendidas; evidências essenciais presentes"]
