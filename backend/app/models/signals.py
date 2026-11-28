from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow
from app.db.types import DecimalText, JSONText


class Keyword(Base):
    __tablename__ = "keywords"
    __table_args__ = (UniqueConstraint("product_id", "term", "language"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    term: Mapped[str] = mapped_column(String(200))
    language: Mapped[str] = mapped_column(String(5))


class MarketSignal(Base):
    """Sinal de demanda/interesse. Métricas: kp_avg_monthly_searches, trends_interest_mean,
    trends_growth_28d, public_orders, cj_listed_num ... Cada uma com unidade e metodologia."""

    __tablename__ = "market_signals"
    __table_args__ = (UniqueConstraint("product_id", "market", "metric", "source", "period_start", "period_end", "term"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    market: Mapped[str] = mapped_column(String(2), index=True)
    term: Mapped[str] = mapped_column(String(200), default="")
    metric: Mapped[str] = mapped_column(String(60))
    value: Mapped[Decimal | None] = mapped_column(DecimalText)
    unit: Mapped[str] = mapped_column(String(40))
    source: Mapped[str] = mapped_column(String(60))
    methodology: Mapped[str | None] = mapped_column(Text)
    period_start: Mapped[date | None]
    period_end: Mapped[date | None]
    extra: Mapped[dict | None] = mapped_column(JSONText)
    evidence_id: Mapped[int] = mapped_column(ForeignKey("evidence.id"))


class TrendPoint(Base):
    """Série bruta do Google Trends (escala relativa 0–100 dentro da consulta)."""

    __tablename__ = "trend_points"
    __table_args__ = (UniqueConstraint("product_id", "market", "term", "query_id", "point_date"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    market: Mapped[str] = mapped_column(String(2))
    term: Mapped[str] = mapped_column(String(200))
    query_id: Mapped[str] = mapped_column(String(64))  # agrupa pontos da mesma consulta/escala
    granularity: Mapped[str] = mapped_column(String(10))  # day | week | month
    point_date: Mapped[date]
    value: Mapped[Decimal | None] = mapped_column(DecimalText)
    below_one: Mapped[bool] = mapped_column(default=False)
    evidence_id: Mapped[int] = mapped_column(ForeignKey("evidence.id"))


class CompetitorOffer(Base):
    __tablename__ = "competitor_offers"
    __table_args__ = (UniqueConstraint("product_id", "market", "url"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    market: Mapped[str] = mapped_column(String(2))
    url: Mapped[str] = mapped_column(Text)
    seller: Mapped[str | None] = mapped_column(String(200))
    price: Mapped[Decimal] = mapped_column(DecimalText)
    currency: Mapped[str] = mapped_column(String(3))
    shipping_price: Mapped[Decimal | None] = mapped_column(DecimalText)
    bundle_qty: Mapped[int] = mapped_column(default=1)
    includes_tax: Mapped[bool | None]
    observed_at: Mapped[datetime] = mapped_column(default=utcnow)
    evidence_id: Mapped[int] = mapped_column(ForeignKey("evidence.id"))


class AdObservation(Base):
    __tablename__ = "ad_observations"
    # o mesmo anúncio pode ser observado em vários mercados/produtos: cada associação é uma observação própria
    __table_args__ = (Index("uq_ad_observation_identity", "product_id", "platform", "canonical_ref",
                            text("coalesce(market, '')"), unique=True),)
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    platform: Mapped[str] = mapped_column(String(30))
    canonical_ref: Mapped[str] = mapped_column(String(400))  # ID do anúncio ou URL canônica
    url: Mapped[str | None] = mapped_column(Text)
    market: Mapped[str | None] = mapped_column(String(2))
    advertiser: Mapped[str | None] = mapped_column(String(200))
    first_seen: Mapped[date | None]
    last_seen: Mapped[date | None]
    status: Mapped[str | None] = mapped_column(String(20))
    metrics: Mapped[dict | None] = mapped_column(JSONText)
    evidence_id: Mapped[int] = mapped_column(ForeignKey("evidence.id"))


class FxRate(Base):
    """Taxa de referência: 1 `base` = `rate` `quote`."""

    __tablename__ = "fx_rates"
    __table_args__ = (UniqueConstraint("base", "quote", "rate_date", "source"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    base: Mapped[str] = mapped_column(String(3))
    quote: Mapped[str] = mapped_column(String(3))
    rate: Mapped[Decimal] = mapped_column(DecimalText)
    rate_date: Mapped[date]
    source: Mapped[str] = mapped_column(String(40))
    evidence_id: Mapped[int] = mapped_column(ForeignKey("evidence.id"))
    collected_at: Mapped[datetime] = mapped_column(default=utcnow)


class CostAssumption(Base):
    """Hipóteses editáveis (taxas, tributos, provisões). market='*' = global."""

    __tablename__ = "cost_assumptions"
    __table_args__ = (UniqueConstraint("market", "key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    market: Mapped[str] = mapped_column(String(2), default="*")
    key: Mapped[str] = mapped_column(String(60))
    value: Mapped[Decimal | None] = mapped_column(DecimalText)
    unit: Mapped[str] = mapped_column(String(20))  # pct | money | days | bool
    currency: Mapped[str | None] = mapped_column(String(3))
    evidence_type: Mapped[str] = mapped_column(String(12), default="assumed")
    source_url: Mapped[str | None] = mapped_column(Text)
    verified_at: Mapped[date | None]
    notes: Mapped[str | None] = mapped_column(Text)
    evidence_id: Mapped[int | None] = mapped_column(ForeignKey("evidence.id"))
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
