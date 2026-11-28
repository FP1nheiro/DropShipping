"""Configuração de negócio editável (persistida no banco, validada, versionada por hash)."""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal

from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.models import AuditEvent, Setting
from app.services.scoring import DEFAULT_WEIGHTS, DIMENSIONS

CONFIG_KEY = "app_config"

DEFAULT_COUNTRIES = ["US", "CA", "GB", "AU", "NZ", "DE", "FR", "ES", "IT", "PT", "NL", "BE", "IE", "AT", "CH"]

DEFAULT_SEARCH_TERMS = [
    "kitchen organizer", "drawer organizer", "cable organizer", "pet grooming brush", "pet water bottle",
    "desk organizer", "travel organizer bag", "car seat gap filler", "car trunk organizer", "silicone kitchen tools",
]

# Termos (sem acento, prefixo de palavra) que bloqueiam produto para revisão. Não é classificação jurídica.
DEFAULT_RESTRICTED = [
    # en
    "medicine", "medical", "medication", "supplement", "vitamin", "cosmetic", "skincare", "serum", "anti aging",
    "snack", "edible", "baby", "infant", "toddler", "pacifier", "weapon", "knife", "gun", "airsoft",
    "pepper spray", "taser", "battery", "lithium", "vape", "e cigarette", "replica", "counterfeit", "helmet",
    "child car seat", "contact lens", "drone", "teeth whitening", "tattoo",
    # pt / es / fr / de / it
    "medicament", "remedio", "suplement", "vitamina", "cosmetic", "bebe", "infantil", "chupeta", "arma", "faca",
    "bateria", "pilha", "cigarro", "replica", "capacete", "lente de contato", "alimento", "comestivel",
    "medikament", "nahrungserganzung", "waffe", "akku", "medicamento", "complemento alimenticio",
]


class TTLConfig(BaseModel):
    shipping_hours: int = Field(24, ge=1, le=24 * 30)
    inventory_hours: int = Field(24, ge=1, le=24 * 30)
    price_hours: int = Field(72, ge=1, le=24 * 30)
    trends_hours: int = Field(24 * 7, ge=1, le=24 * 90)
    fx_hours: int = Field(24, ge=1, le=24 * 14)
    keywords_hours: int = Field(24 * 30, ge=1, le=24 * 365)
    competitors_hours: int = Field(24 * 7, ge=1, le=24 * 90)


class AppConfig(BaseModel):
    budget_brl: Decimal = Decimal(300)
    reserve_brl: Decimal = Decimal(70)
    target_cost_usd: Decimal = Decimal(6)
    cost_ceiling_usd: Decimal = Decimal(8)
    price_min_usd: Decimal = Decimal(25)
    price_max_usd: Decimal = Decimal(60)
    margin_target: Decimal = Decimal("0.25")
    delivery_target_days: int = Field(10, ge=1, le=90)
    min_confidence: Decimal = Decimal(70)
    assumed_markup: Decimal = Decimal(3)
    target_profit_brl: Decimal = Decimal(2000)
    fixed_costs_month_brl: Decimal | None = None
    countries: list[str] = Field(default_factory=lambda: list(DEFAULT_COUNTRIES))
    search_terms: list[str] = Field(default_factory=lambda: list(DEFAULT_SEARCH_TERMS))
    restricted_keywords: list[str] = Field(default_factory=lambda: list(DEFAULT_RESTRICTED))
    category_risk: dict[str, str] = Field(default_factory=dict)  # categoria -> low|medium|high (hipótese)
    weights: dict[str, Decimal] = Field(default_factory=lambda: dict(DEFAULT_WEIGHTS))
    schedule_enabled: bool = True
    schedule_cron: str = "0 6 * * *"
    timezone: str = "America/Recife"
    max_products_per_run: int = Field(50, ge=1, le=500)
    max_quoted_candidates: int = Field(10, ge=0, le=50)
    max_markets_per_candidate: int = Field(5, ge=1, le=15)
    ttl: TTLConfig = Field(default_factory=TTLConfig)

    @model_validator(mode="after")
    def _consistency(self) -> AppConfig:
        if self.budget_brl <= 0 or self.reserve_brl < 0 or self.reserve_brl >= self.budget_brl:
            raise ValueError("orçamento deve ser > 0 e reserva entre 0 e o orçamento")
        if self.target_cost_usd <= 0 or self.cost_ceiling_usd < self.target_cost_usd:
            raise ValueError("teto de custo deve ser >= custo alvo > 0")
        if self.price_min_usd <= 0 or self.price_max_usd < self.price_min_usd:
            raise ValueError("faixa de preço inválida")
        if not (Decimal(0) < self.margin_target < Decimal(1)):
            raise ValueError("margem alvo deve estar entre 0 e 1")
        if not (Decimal(0) <= self.min_confidence <= Decimal(100)):
            raise ValueError("confiança mínima deve estar entre 0 e 100")
        if self.assumed_markup < 1:
            raise ValueError("markup assumido deve ser >= 1")
        if set(self.weights) != set(DIMENSIONS) or any(w < 0 for w in self.weights.values()) \
                or sum(self.weights.values()) <= 0:
            raise ValueError(f"pesos devem cobrir {DIMENSIONS} com valores >= 0")
        self.countries = [c.strip().upper() for c in self.countries if c.strip()]
        if not self.countries or any(len(c) != 2 or not c.isalpha() for c in self.countries):
            raise ValueError("países devem ser ISO 3166-1 alpha-2")
        from app.services.markets import SUPPORTED_MARKETS
        unsupported = [c for c in self.countries if c not in SUPPORTED_MARKETS]
        if unsupported:
            raise ValueError(f"mercados sem metadados cadastrados: {unsupported}; suportados: {sorted(SUPPORTED_MARKETS)}")
        if any(v not in {"low", "medium", "high"} for v in self.category_risk.values()):
            raise ValueError("category_risk aceita low|medium|high")
        parts = self.schedule_cron.split()
        if len(parts) != 5:
            raise ValueError("schedule_cron deve ter 5 campos (min hora dia mês dia_semana)")
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        from apscheduler.triggers.cron import CronTrigger

        try:
            tz = ZoneInfo(self.timezone)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"timezone inválido: {self.timezone}") from exc
        try:
            CronTrigger.from_crontab(self.schedule_cron, timezone=tz)
        except ValueError as exc:
            raise ValueError(f"schedule_cron inválido: {exc}") from exc
        return self

    @property
    def available_capital_brl(self) -> Decimal:
        return self.budget_brl - self.reserve_brl

    def version(self) -> str:
        raw = json.dumps(self.model_dump(mode="json"), sort_keys=True).encode()
        return "cfg-" + hashlib.sha256(raw).hexdigest()[:12]


def load_config(db: Session) -> AppConfig:
    row = db.get(Setting, CONFIG_KEY)
    if row is None or not isinstance(row.value, dict):
        from app.core.config import get_settings

        env = get_settings()  # defaults iniciais vindos do .env; depois a config editável no banco prevalece
        return AppConfig(schedule_cron=env.schedule_cron, timezone=env.tz, schedule_enabled=env.scheduler_enabled,
                         max_products_per_run=env.max_products_per_run, max_quoted_candidates=env.max_quoted_candidates,
                         max_markets_per_candidate=env.max_markets_per_candidate)
    return AppConfig.model_validate(row.value)


def save_config(db: Session, cfg: AppConfig, actor: str = "operator") -> AppConfig:
    cfg = AppConfig.model_validate(cfg.model_dump())
    row = db.get(Setting, CONFIG_KEY)
    data = cfg.model_dump(mode="json")
    if row is None:
        db.add(Setting(key=CONFIG_KEY, value=data))
    else:
        row.value = data
        row.updated_at = utcnow()
    db.add(AuditEvent(actor=actor, action="settings.update", target=CONFIG_KEY, details={"version": cfg.version()}))
    db.flush()
    return cfg
