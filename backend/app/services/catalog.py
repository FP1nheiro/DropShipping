"""Persistência de catálogo com proveniência, dedup e snapshots append-only."""

from __future__ import annotations

import difflib
import hashlib
import json
import re
import unicodedata
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Evidence,
    InventorySnapshot,
    PriceSnapshot,
    Product,
    ShippingQuote,
    Supplier,
    SupplierListing,
    Variant,
)

EVIDENCE_TYPES = {"observed", "estimated", "derived", "assumed", "missing", "demo"}


def normalize_name(name: str) -> str:
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def content_hash(data: Any) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()


def new_evidence(db: Session, *, provider: str, evidence_type: str, source_url: str | None = None,
                 source_ref: str | None = None, geo: str | None = None, units: str | None = None,
                 observed_at: datetime | None = None, period_start: datetime | None = None,
                 period_end: datetime | None = None, notes: str | None = None, expires_at: datetime | None = None,
                 import_batch_id: int | None = None, raw: Any = None) -> Evidence:
    if evidence_type not in EVIDENCE_TYPES:
        raise ValueError(f"evidence_type inválido: {evidence_type}")
    ev = Evidence(provider=provider, evidence_type=evidence_type, source_url=source_url, source_ref=source_ref,
                  geo=geo, units=units, observed_at=observed_at, period_start=period_start, period_end=period_end,
                  notes=notes, expires_at=expires_at, import_batch_id=import_batch_id,
                  raw_hash=content_hash(raw) if raw is not None else None)
    db.add(ev)
    db.flush()
    return ev


def get_or_create_supplier(db: Session, name: str, provider: str, url: str | None = None) -> Supplier:
    s = db.scalar(select(Supplier).where(Supplier.name == name))
    if s is None:
        s = Supplier(name=name, provider=provider, url=url)
        db.add(s)
        db.flush()
    return s


def find_product(db: Session, *, provider: str | None = None, external_id: str | None = None,
                 gtin: str | None = None, name: str | None = None) -> Product | None:
    if provider and external_id:
        lst = db.scalar(select(SupplierListing).where(SupplierListing.provider == provider,
                                                      SupplierListing.external_id == external_id).limit(1))
        if lst:
            return lst.variant.product
    if gtin:
        p = db.scalar(select(Product).where(Product.gtin == gtin))
        if p:
            return p
    if name:
        return db.scalar(select(Product).where(Product.normalized_name == normalize_name(name)).limit(1))
    return None


def similar_products(db: Session, name: str, threshold: float = 0.85, limit: int = 3) -> list[tuple[int, str, float]]:
    """Sugestões fuzzy: NUNCA mescladas automaticamente."""
    target = normalize_name(name)
    out = []
    for pid, nn, nm in db.execute(select(Product.id, Product.normalized_name, Product.name)):
        if nn == target:
            continue
        r = difflib.SequenceMatcher(None, target, nn).ratio()
        if r >= threshold:
            out.append((pid, nm, round(r, 3)))
    return sorted(out, key=lambda x: -x[2])[:limit]


def upsert_product(db: Session, *, name: str, category: str | None, provider: str | None,
                   external_id: str | None, gtin: str | None = None, image_url: str | None = None,
                   image_source: str | None = None, description: str | None = None) -> Product:
    p = find_product(db, provider=provider, external_id=external_id, gtin=gtin, name=name)
    if p is None:
        p = Product(name=name.strip(), normalized_name=normalize_name(name), category=category, gtin=gtin,
                    image_url=image_url, image_source=image_source, description=description, aliases=[])
        db.add(p)
        db.flush()
    else:
        if category and not p.category:
            p.category = category
        if image_url and not p.image_url:
            p.image_url, p.image_source = image_url, image_source
    return p


def upsert_variant(db: Session, product: Product, *, sku: str, name: str | None = None,
                   attributes: dict | None = None, weight_g: Decimal | None = None,
                   dims: tuple[Decimal | None, Decimal | None, Decimal | None] = (None, None, None)) -> Variant:
    v = db.scalar(select(Variant).where(Variant.product_id == product.id, Variant.sku == sku))
    if v is None:
        v = Variant(product_id=product.id, sku=sku, name=name, attributes=attributes or {}, weight_g=weight_g,
                    length_mm=dims[0], width_mm=dims[1], height_mm=dims[2])
        db.add(v)
        db.flush()
    else:
        if weight_g is not None:
            v.weight_g = weight_g
        if name:
            v.name = name
    return v


def upsert_listing(db: Session, *, supplier: Supplier, variant: Variant, provider: str, external_id: str,
                   external_variant_id: str, price: Decimal | None, currency: str | None,
                   origin_country: str | None, url: str | None, evidence: Evidence) -> SupplierListing:
    lst = db.scalar(select(SupplierListing).where(SupplierListing.provider == provider,
                                                  SupplierListing.external_id == external_id,
                                                  SupplierListing.external_variant_id == external_variant_id))
    if lst is None:
        lst = SupplierListing(supplier_id=supplier.id, variant_id=variant.id, provider=provider,
                              external_id=external_id, external_variant_id=external_variant_id)
        db.add(lst)
    lst.url = url or lst.url
    lst.origin_country = origin_country or lst.origin_country
    if price is not None and currency:
        lst.price, lst.currency, lst.price_evidence_id = price, currency, evidence.id
    db.flush()
    if price is not None and currency:
        db.add(PriceSnapshot(listing_id=lst.id, price=price, currency=currency, evidence_id=evidence.id))
    return lst


def add_inventory(db: Session, listing: SupplierListing, *, country_code: str | None, quantity: int | None,
                  evidence: Evidence, collected_at: datetime | None = None) -> InventorySnapshot:
    """`collected_at` = momento da observação na fonte (não o da importação)."""
    snap = InventorySnapshot(listing_id=listing.id, country_code=country_code, quantity=quantity,
                             evidence_id=evidence.id, **({"collected_at": collected_at} if collected_at else {}))
    db.add(snap)
    db.flush()
    return snap


def add_shipping_quote(db: Session, listing: SupplierListing, **kw: Any) -> ShippingQuote:
    q = ShippingQuote(listing_id=listing.id, **kw)
    db.add(q)
    db.flush()
    return q


def stocked_origin(db: Session, listing: SupplierListing, dest_country: str) -> str | None:
    """Armazém de origem para cotar frete: o destino se tiver estoque, senão o primeiro país com estoque
    (snapshot mais recente por país). None quando não há estoque conhecido."""
    latest: dict[str, InventorySnapshot] = {}
    for snap in db.scalars(select(InventorySnapshot).where(InventorySnapshot.listing_id == listing.id)):
        if not snap.country_code:
            continue
        cur = latest.get(snap.country_code)
        if cur is None or (snap.collected_at, snap.id) > (cur.collected_at, cur.id):
            latest[snap.country_code] = snap
    stocked = sorted(c for c, snap in latest.items() if (snap.quantity or 0) > 0)
    if not stocked:
        return None
    return dest_country if dest_country in stocked else stocked[0]
