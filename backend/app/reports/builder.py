"""Relatórios Markdown/CSV por execução (seção 15). CSV neutraliza fórmulas."""

from __future__ import annotations

import csv
import io
from datetime import UTC
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import JobRun, Opportunity, Product, SupplierListing
from app.services.csv_safety import neutralize_formula

STATUS_ORDER = ["review_ready", "approved_for_test", "below_target", "needs_evidence", "not_viable", "blocked"]
CSV_COLUMNS = ["opportunity_id", "status", "product", "variant_sku", "market", "supplier", "supplier_url",
               "suggested_price", "price_currency", "price_basis", "landed_cost_usd", "contribution_pre_ads_usd",
               "margin_pre_ads", "delivery_days_max", "cash_upfront_brl", "score_observed", "coverage", "confidence",
               "score_adjusted", "reasons", "missing", "evidence_ids", "demo"]


def _f(d: Decimal | None, places: str = "0.01") -> str:
    return "" if d is None else str(d.quantize(Decimal(places)))


def _rows(db: Session, run_id: int) -> list[tuple[Opportunity, Product, SupplierListing]]:
    q = (select(Opportunity, Product, SupplierListing)
         .join(Product, Product.id == Opportunity.product_id)
         .join(SupplierListing, SupplierListing.id == Opportunity.listing_id)
         .where(Opportunity.run_id == run_id))
    rows = list(db.execute(q).tuples())
    rows.sort(key=lambda t: (STATUS_ORDER.index(t[0].status) if t[0].status in STATUS_ORDER else 99,
                             -(t[0].score_adjusted or Decimal(-1))))
    return rows


def build_csv(db: Session, run_id: int, demo: bool) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(CSV_COLUMNS)
    for o, p, lst in _rows(db, run_id):
        vals = [o.id, o.status, p.name, lst.variant.sku, o.market, lst.supplier.name, lst.url or "",
                _f(o.suggested_price), o.price_currency or "", o.price_basis or "", _f(o.landed_cost_usd),
                _f(o.contribution_pre_ads), _f(o.margin_pre_ads, "0.0001"), o.delivery_days_max or "",
                _f(o.cash_upfront_brl), _f(o.score_observed), _f(o.coverage), _f(o.confidence), _f(o.score_adjusted),
                " | ".join(o.status_reasons), " | ".join(o.missing), " ".join(map(str, o.evidence_ids)),
                "DEMO" if demo else ""]
        w.writerow([neutralize_formula(v) for v in vals])
    return buf.getvalue()


def build_markdown(db: Session, run_id: int, demo: bool, tz: str = "America/Recife") -> str:
    run = db.get(JobRun, run_id)
    if run is None:
        raise ValueError("execução inexistente")
    rows = _rows(db, run_id)
    created = run.created_at.replace(tzinfo=UTC)
    local = created.astimezone(ZoneInfo(tz))
    c = run.counters or {}
    out: list[str] = []
    if demo:
        out += ["> ⚠️ **DADOS DE DEMONSTRAÇÃO (fictícios).** Nada neste relatório é observação real.", ""]
    out += [f"# Global Hunter AI — relatório da execução #{run.id}", "",
            f"- Status: **{run.status}** · gatilho: {run.trigger} · config: `{run.config_version}`",
            f"- Criada: {local:%d/%m/%Y %H:%M} ({tz}) · {created:%Y-%m-%d %H:%M} UTC",
            f"- Escopo: países {', '.join((run.params or {}).get('countries', []))}; "
            f"máx. produtos {(run.params or {}).get('max_products')}",
            f"- Quantidades: descobertos {c.get('discovered', 0)}, candidatos {c.get('candidates', 0)}, "
            f"pré-filtrados fora {c.get('prefiltered_out', 0)}, cotações {c.get('quotes_fetched', 0)}, "
            f"análises {c.get('analyzed', 0)}", ""]
    if run.unavailable_sources:
        out += ["## Fontes indisponíveis/falhas", ""] + [f"- {s}" for s in run.unavailable_sources] + [""]
    by_status: dict[str, list] = {}
    for t in rows:
        by_status.setdefault(t[0].status, []).append(t)
    ready = by_status.get("review_ready", []) + by_status.get("approved_for_test", [])
    out += ["## Oportunidades prontas para revisão humana", ""]
    if not ready:
        out += ["Nenhuma oportunidade atingiu os critérios (`review_ready`). Isso é um resultado válido: "
                "complete as evidências pendentes abaixo em vez de forçar um top 10.", ""]
    else:
        out += ["| # | Produto | País | Preço | Custo US$ | Contrib. US$ | Margem | Prazo | Caixa R$ | Score aj. | Conf. |",
                "|---|---|---|---|---|---|---|---|---|---|---|"]
        for i, (o, p, lst) in enumerate(ready[:10], 1):
            out.append(f"| {i} | {p.name} ({lst.variant.sku}) | {o.market} | {_f(o.suggested_price)} {o.price_currency} "
                       f"({o.price_basis}) | {_f(o.landed_cost_usd)} | {_f(o.contribution_pre_ads)} | "
                       f"{_f((o.margin_pre_ads or Decimal(0)) * 100, '0.1')}% | {o.delivery_days_max}d | "
                       f"{_f(o.cash_upfront_brl)} | {_f(o.score_adjusted)} | {_f(o.confidence, '1')} |")
        out.append("")
        out.append("Próxima ação humana: validar fornecedor, amostra, tributos e política de devolução antes de qualquer teste.")
        out.append("")
    for status, title in [("below_target", "Abaixo da meta"), ("needs_evidence", "Pendentes de evidência"),
                          ("not_viable", "Inviáveis"), ("blocked", "Bloqueados")]:
        items = by_status.get(status, [])
        if not items:
            continue
        out += [f"## {title} ({len(items)})", ""]
        for o, p, _lst in items[:25]:
            out.append(f"- **{p.name}** · {o.market}: {'; '.join(o.status_reasons)}")
        if len(items) > 25:
            out.append(f"- … e mais {len(items) - 25}")
        out.append("")
    if run.pending_tasks:
        out += ["## Tarefas de importação manual sugeridas", ""] + [f"- {t}" for t in run.pending_tasks[:30]] + [""]
    cmp_ = (run.progress or {}).get("comparison")
    if cmp_:
        out += ["## Comparação com a execução anterior", "",
                f"- Execução anterior: #{cmp_.get('previous_run_id')}",
                f"- Mudanças de status: {cmp_.get('status_changes', 0)} · variações de score > 5 pts: "
                f"{cmp_.get('score_changes', 0)}",
                "- Variações refletem sinais de busca/interesse e custos, não crescimento de vendas.", ""]
    out += ["---", "Score é heurística versionada (não é probabilidade de sucesso). Lucro não garantido. "
            "Decisão comercial final é humana. Tributos exigem validação profissional."]
    return "\n".join(out)
