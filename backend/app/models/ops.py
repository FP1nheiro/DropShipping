from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow
from app.db.types import DecimalText, JSONText


class ImportBatch(Base):
    __tablename__ = "import_batches"
    __table_args__ = (UniqueConstraint("kind", "sha256"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(30))
    filename: Mapped[str | None] = mapped_column(String(255))
    sha256: Mapped[str] = mapped_column(String(64))
    rows_total: Mapped[int]
    rows_imported: Mapped[int]
    rows_rejected: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class JobRun(Base):
    __tablename__ = "job_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(30), default="research")
    trigger: Mapped[str] = mapped_column(String(20))  # manual | scheduled | recovery | cli
    status: Mapped[str] = mapped_column(String(12), index=True)  # queued running partial completed failed canceled
    params: Mapped[dict] = mapped_column(JSONText)
    current_stage: Mapped[str | None] = mapped_column(String(40))
    progress: Mapped[dict | None] = mapped_column(JSONText)
    counters: Mapped[dict | None] = mapped_column(JSONText)
    unavailable_sources: Mapped[list | None] = mapped_column(JSONText)
    pending_tasks: Mapped[list | None] = mapped_column(JSONText)
    error: Mapped[str | None] = mapped_column(Text)
    cancel_requested: Mapped[bool] = mapped_column(default=False)
    config_version: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    scheduled_for: Mapped[datetime | None]


class JobRunLog(Base):
    __tablename__ = "job_run_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("job_runs.id", ondelete="CASCADE"), index=True)
    ts: Mapped[datetime] = mapped_column(default=utcnow)
    level: Mapped[str] = mapped_column(String(10))
    stage: Mapped[str | None] = mapped_column(String(40))
    message: Mapped[str] = mapped_column(Text)


class AppLock(Base):
    """Lock entre processos (API e scheduler) para impedir execução concorrente."""

    __tablename__ = "app_locks"
    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    owner: Mapped[str] = mapped_column(String(80))
    acquired_at: Mapped[datetime] = mapped_column(default=utcnow)
    expires_at: Mapped[datetime]


class ProviderUsage(Base):
    __tablename__ = "provider_usage"
    __table_args__ = (Index("ix_usage_provider_ts", "provider", "ts"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(40))
    operation: Mapped[str] = mapped_column(String(60))
    run_id: Mapped[int | None] = mapped_column(ForeignKey("job_runs.id", ondelete="SET NULL"))
    ts: Mapped[datetime] = mapped_column(default=utcnow)
    http_status: Mapped[int | None]
    api_code: Mapped[str | None] = mapped_column(String(20))
    points: Mapped[int] = mapped_column(default=0)
    duration_ms: Mapped[int | None]
    ok: Mapped[bool]


class Opportunity(Base):
    """Unidade de análise: variante + listing (fornecedor/armazém) + destino + cenário."""

    __tablename__ = "opportunities"
    __table_args__ = (Index("ix_opp_run_rank", "run_id", "score_adjusted"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("job_runs.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    variant_id: Mapped[int] = mapped_column(ForeignKey("variants.id", ondelete="CASCADE"))
    listing_id: Mapped[int] = mapped_column(ForeignKey("supplier_listings.id", ondelete="CASCADE"))
    market: Mapped[str] = mapped_column(String(2), index=True)
    status: Mapped[str] = mapped_column(String(20), index=True)
    status_reasons: Mapped[list] = mapped_column(JSONText)
    score_observed: Mapped[Decimal | None] = mapped_column(DecimalText)
    coverage: Mapped[Decimal] = mapped_column(DecimalText)
    confidence: Mapped[Decimal] = mapped_column(DecimalText)
    score_adjusted: Mapped[Decimal | None] = mapped_column(DecimalText)
    suggested_price: Mapped[Decimal | None] = mapped_column(DecimalText)
    price_currency: Mapped[str | None] = mapped_column(String(3))
    price_basis: Mapped[str | None] = mapped_column(String(20))  # competitor_median | markup_assumed
    landed_cost_usd: Mapped[Decimal | None] = mapped_column(DecimalText)
    contribution_pre_ads: Mapped[Decimal | None] = mapped_column(DecimalText)
    margin_pre_ads: Mapped[Decimal | None] = mapped_column(DecimalText)
    delivery_days_max: Mapped[int | None]
    cash_upfront_brl: Mapped[Decimal | None] = mapped_column(DecimalText)
    breakdown: Mapped[dict] = mapped_column(JSONText)
    finance: Mapped[dict] = mapped_column(JSONText)
    missing: Mapped[list] = mapped_column(JSONText)
    evidence_ids: Mapped[list] = mapped_column(JSONText)
    config_version: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class OpportunityReview(Base):
    __tablename__ = "opportunity_reviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id", ondelete="CASCADE"), index=True)
    decision: Mapped[str] = mapped_column(String(20))  # approved_for_test | rejected | needs_more_evidence
    note: Mapped[str | None] = mapped_column(Text)
    author: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class WatchlistItem(Base):
    __tablename__ = "watchlist_items"
    __table_args__ = (UniqueConstraint("product_id", "market"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    market: Mapped[str] = mapped_column(String(2), default="*")
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class WatchlistEvent(Base):
    __tablename__ = "watchlist_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("watchlist_items.id", ondelete="CASCADE"), index=True)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("job_runs.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(30))  # price_change | stock_change | score_change | status_change
    payload: Mapped[dict] = mapped_column(JSONText)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(default=utcnow)
    actor: Mapped[str] = mapped_column(String(80))
    action: Mapped[str] = mapped_column(String(60))
    target: Mapped[str | None] = mapped_column(String(120))
    details: Mapped[dict | None] = mapped_column(JSONText)


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[dict | list | str | int | None] = mapped_column(JSONText)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
