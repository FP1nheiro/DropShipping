from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utcnow
from app.db.types import DecimalText, JSONText


class Evidence(Base):
    """Proveniência de todo número decisivo."""

    __tablename__ = "evidence"
    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(40), index=True)
    source_url: Mapped[str | None] = mapped_column(Text)
    source_ref: Mapped[str | None] = mapped_column(String(300))
    collected_at: Mapped[datetime] = mapped_column(default=utcnow)
    observed_at: Mapped[datetime | None]
    period_start: Mapped[datetime | None]
    period_end: Mapped[datetime | None]
    geo: Mapped[str | None] = mapped_column(String(10))
    units: Mapped[str | None] = mapped_column(String(40))
    # observed | estimated | derived | assumed | missing | demo
    evidence_type: Mapped[str] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(20), default="active")
    raw_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    notes: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime | None]
    import_batch_id: Mapped[int | None] = mapped_column(ForeignKey("import_batches.id"))


class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(300))
    normalized_name: Mapped[str] = mapped_column(String(300), index=True)
    category: Mapped[str | None] = mapped_column(String(200))
    aliases: Mapped[list | None] = mapped_column(JSONText)
    description: Mapped[str | None] = mapped_column(Text)
    attributes: Mapped[dict | None] = mapped_column(JSONText)
    image_url: Mapped[str | None] = mapped_column(Text)
    image_source: Mapped[str | None] = mapped_column(String(200))
    gtin: Mapped[str | None] = mapped_column(String(20), index=True)
    status: Mapped[str] = mapped_column(String(20), default="active")
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
    variants: Mapped[list[Variant]] = relationship(back_populates="product", cascade="all, delete-orphan")


class Variant(Base):
    __tablename__ = "variants"
    __table_args__ = (UniqueConstraint("product_id", "sku"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    sku: Mapped[str] = mapped_column(String(120))
    name: Mapped[str | None] = mapped_column(String(300))
    attributes: Mapped[dict | None] = mapped_column(JSONText)
    weight_g: Mapped[Decimal | None] = mapped_column(DecimalText)
    length_mm: Mapped[Decimal | None] = mapped_column(DecimalText)
    width_mm: Mapped[Decimal | None] = mapped_column(DecimalText)
    height_mm: Mapped[Decimal | None] = mapped_column(DecimalText)
    product: Mapped[Product] = relationship(back_populates="variants")


class Supplier(Base):
    __tablename__ = "suppliers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    provider: Mapped[str] = mapped_column(String(40))
    url: Mapped[str | None] = mapped_column(Text)


class Warehouse(Base):
    __tablename__ = "warehouses"
    __table_args__ = (UniqueConstraint("supplier_id", "code"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"))
    code: Mapped[str] = mapped_column(String(60))
    name: Mapped[str | None] = mapped_column(String(200))
    country_code: Mapped[str | None] = mapped_column(String(2))


class SupplierListing(Base):
    """Oferta de um fornecedor para uma variante. Chave de dedup (provider, external_id, external_variant_id)."""

    __tablename__ = "supplier_listings"
    __table_args__ = (UniqueConstraint("provider", "external_id", "external_variant_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), index=True)
    variant_id: Mapped[int] = mapped_column(ForeignKey("variants.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(40))
    external_id: Mapped[str] = mapped_column(String(120))
    external_variant_id: Mapped[str] = mapped_column(String(120), default="")
    url: Mapped[str | None] = mapped_column(Text)
    price: Mapped[Decimal | None] = mapped_column(DecimalText)
    currency: Mapped[str | None] = mapped_column(String(3))
    origin_country: Mapped[str | None] = mapped_column(String(2))
    price_evidence_id: Mapped[int | None] = mapped_column(ForeignKey("evidence.id"))
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
    supplier: Mapped[Supplier] = relationship()
    variant: Mapped[Variant] = relationship()


class PriceSnapshot(Base):
    """Histórico append-only de preço do fornecedor."""

    __tablename__ = "price_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("supplier_listings.id", ondelete="CASCADE"), index=True)
    price: Mapped[Decimal] = mapped_column(DecimalText)
    currency: Mapped[str] = mapped_column(String(3))
    evidence_id: Mapped[int] = mapped_column(ForeignKey("evidence.id"))
    collected_at: Mapped[datetime] = mapped_column(default=utcnow)


class InventorySnapshot(Base):
    __tablename__ = "inventory_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("supplier_listings.id", ondelete="CASCADE"), index=True)
    warehouse_id: Mapped[int | None] = mapped_column(ForeignKey("warehouses.id"))
    country_code: Mapped[str | None] = mapped_column(String(2))
    quantity: Mapped[int | None]
    evidence_id: Mapped[int] = mapped_column(ForeignKey("evidence.id"))
    collected_at: Mapped[datetime] = mapped_column(default=utcnow)


class Market(Base):
    __tablename__ = "markets"
    code: Mapped[str] = mapped_column(String(2), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    languages: Mapped[list] = mapped_column(JSONText)
    currency: Mapped[str] = mapped_column(String(3))
    representative_postcodes: Mapped[list] = mapped_column(JSONText)
    region: Mapped[str] = mapped_column(String(10))
    enabled: Mapped[bool] = mapped_column(default=True)
    regulatory_profile: Mapped[dict | None] = mapped_column(JSONText)
    payment_notes: Mapped[str | None] = mapped_column(Text)


class ShippingQuote(Base):
    __tablename__ = "shipping_quotes"
    __table_args__ = (Index("ix_quote_lookup", "listing_id", "dest_country"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("supplier_listings.id", ondelete="CASCADE"))
    origin_country: Mapped[str | None] = mapped_column(String(2))
    dest_country: Mapped[str] = mapped_column(String(2))
    postcode: Mapped[str | None] = mapped_column(String(20))
    method: Mapped[str] = mapped_column(String(120))
    quantity: Mapped[int] = mapped_column(default=1)
    cost: Mapped[Decimal] = mapped_column(DecimalText)
    currency: Mapped[str] = mapped_column(String(3))
    days_min: Mapped[int | None]
    days_max: Mapped[int | None]
    processing_days: Mapped[int | None]
    tracking: Mapped[bool | None]
    tax_status: Mapped[str | None] = mapped_column(String(40))  # ddp_confirmed | dap | unknown
    taxes_fee: Mapped[Decimal | None] = mapped_column(DecimalText)
    evidence_id: Mapped[int] = mapped_column(ForeignKey("evidence.id"))
    collected_at: Mapped[datetime] = mapped_column(default=utcnow)
    valid_until: Mapped[datetime | None]
