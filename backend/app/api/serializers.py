from __future__ import annotations

from typing import Any

from app.models import (
    AdObservation,
    CompetitorOffer,
    Evidence,
    JobRun,
    Opportunity,
    Product,
    ShippingQuote,
    SupplierListing,
)


def evidence(e: Evidence | None) -> dict[str, Any] | None:
    if e is None:
        return None
    return {"id": e.id, "provider": e.provider, "source_url": e.source_url, "source_ref": e.source_ref,
            "collected_at": e.collected_at, "observed_at": e.observed_at, "period_start": e.period_start,
            "period_end": e.period_end, "geo": e.geo, "units": e.units, "evidence_type": e.evidence_type,
            "status": e.status, "notes": e.notes, "expires_at": e.expires_at, "import_batch_id": e.import_batch_id}


def opportunity(o: Opportunity, p: Product | None = None, lst: SupplierListing | None = None,
                full: bool = False) -> dict[str, Any]:
    d: dict[str, Any] = {
        "id": o.id, "run_id": o.run_id, "product_id": o.product_id, "variant_id": o.variant_id,
        "listing_id": o.listing_id, "market": o.market, "status": o.status, "status_reasons": o.status_reasons,
        "score_observed": o.score_observed, "coverage": o.coverage, "confidence": o.confidence,
        "score_adjusted": o.score_adjusted, "suggested_price": o.suggested_price, "price_currency": o.price_currency,
        "price_basis": o.price_basis, "landed_cost_usd": o.landed_cost_usd,
        "contribution_pre_ads": o.contribution_pre_ads, "margin_pre_ads": o.margin_pre_ads,
        "delivery_days_max": o.delivery_days_max, "cash_upfront_brl": o.cash_upfront_brl,
        "missing_count": len(o.missing or []), "created_at": o.created_at, "config_version": o.config_version,
    }
    if p is not None:
        d["product"] = {"id": p.id, "name": p.name, "category": p.category, "image_url": p.image_url,
                        "image_source": p.image_source}
    if lst is not None:
        d["supplier"] = {"id": lst.supplier.id, "name": lst.supplier.name, "url": lst.url,
                         "provider": lst.provider, "origin_country": lst.origin_country}
        d["variant_sku"] = lst.variant.sku
    if full:
        d.update({"breakdown": o.breakdown, "finance": o.finance, "missing": o.missing, "evidence_ids": o.evidence_ids})
    return d


def run(r: JobRun) -> dict[str, Any]:
    return {"id": r.id, "kind": r.kind, "trigger": r.trigger, "status": r.status, "params": r.params,
            "current_stage": r.current_stage, "progress": r.progress, "counters": r.counters,
            "unavailable_sources": r.unavailable_sources, "pending_tasks_count": len(r.pending_tasks or []),
            "error": r.error, "cancel_requested": r.cancel_requested, "config_version": r.config_version,
            "created_at": r.created_at, "started_at": r.started_at, "finished_at": r.finished_at,
            "scheduled_for": r.scheduled_for}


def quote(q: ShippingQuote) -> dict[str, Any]:
    return {"id": q.id, "listing_id": q.listing_id, "origin_country": q.origin_country, "dest_country": q.dest_country,
            "postcode": q.postcode, "method": q.method, "quantity": q.quantity, "cost": q.cost, "currency": q.currency,
            "days_min": q.days_min, "days_max": q.days_max, "processing_days": q.processing_days,
            "tracking": q.tracking, "tax_status": q.tax_status, "taxes_fee": q.taxes_fee, "evidence_id": q.evidence_id,
            "collected_at": q.collected_at, "valid_until": q.valid_until}


def competitor(c: CompetitorOffer) -> dict[str, Any]:
    return {"id": c.id, "market": c.market, "url": c.url, "seller": c.seller, "price": c.price, "currency": c.currency,
            "shipping_price": c.shipping_price, "bundle_qty": c.bundle_qty, "includes_tax": c.includes_tax,
            "observed_at": c.observed_at, "evidence_id": c.evidence_id}


def ad(a: AdObservation) -> dict[str, Any]:
    return {"id": a.id, "platform": a.platform, "url": a.url, "market": a.market, "advertiser": a.advertiser,
            "first_seen": a.first_seen, "last_seen": a.last_seen, "status": a.status, "evidence_id": a.evidence_id}
