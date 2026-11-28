"""Contrato comum dos provedores (seção 5.4)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable


class ProviderState(StrEnum):
    READY = "ready"
    MISSING_CREDENTIALS = "missing_credentials"
    NOT_SUPPORTED = "not_supported"
    NEEDS_APPROVAL = "needs_approval"
    QUOTA_EXHAUSTED = "quota_exhausted"
    DISABLED = "disabled"
    ERROR = "error"


class Operation(StrEnum):
    DISCOVER = "discover"
    GET_PRODUCT = "get_product"
    GET_VARIANTS = "get_variants"
    QUOTE_SHIPPING = "quote_shipping"
    MARKET_SIGNALS = "get_market_signals"
    FX_RATES = "fx_rates"
    CSV_IMPORT = "csv_import"


@dataclass
class ProviderHealth:
    name: str
    state: ProviderState
    message: str
    capabilities: list[str]
    live_validated: bool = False  # True apenas após resposta real autenticada
    docs_verified_at: str | None = None
    docs_urls: list[str] = field(default_factory=list)
    quota: dict[str, Any] | None = None
    fallback: str | None = None
    paid: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name, "state": self.state.value, "message": self.message,
            "capabilities": self.capabilities, "live_validated": self.live_validated,
            "docs_verified_at": self.docs_verified_at, "docs_urls": self.docs_urls,
            "quota": self.quota, "fallback": self.fallback, "paid": self.paid,
        }


class ProviderUnavailable(Exception):
    def __init__(self, state: ProviderState, message: str):
        super().__init__(message)
        self.state = state
        self.message = message


class AuthError(ProviderUnavailable):
    def __init__(self, message: str):
        super().__init__(ProviderState.ERROR, message)


class QuotaExhausted(ProviderUnavailable):
    def __init__(self, message: str):
        super().__init__(ProviderState.QUOTA_EXHAUSTED, message)


@dataclass
class DiscoveredProduct:
    provider: str
    external_id: str
    name: str
    sku: str | None
    category: str | None
    image_url: str | None
    price_min: Decimal | None
    price_max: Decimal | None
    currency: str
    source_url: str | None
    listed_num: int | None = None
    warehouse_inventory: int | None = None
    raw_fields: dict[str, Any] = field(default_factory=dict)


@dataclass
class VariantInfo:
    external_variant_id: str
    sku: str
    name: str | None
    attributes: dict[str, Any]
    price: Decimal | None
    currency: str
    weight_g: Decimal | None
    length_mm: Decimal | None = None
    width_mm: Decimal | None = None
    height_mm: Decimal | None = None
    inventories: list[dict[str, Any]] = field(default_factory=list)  # [{country_code, quantity, kind}]


@dataclass
class ProductDetail:
    provider: str
    external_id: str
    name: str
    sku: str | None
    category: str | None
    description: str | None
    image_url: str | None
    source_url: str | None
    weight_g: Decimal | None
    variants: list[VariantInfo]
    logistics_attributes: list[str] = field(default_factory=list)


@dataclass
class ShippingRequest:
    external_variant_id: str
    origin_country: str
    dest_country: str
    postcode: str | None
    quantity: int = 1


@dataclass
class ShippingOption:
    method: str
    cost: Decimal
    currency: str
    days_min: int | None
    days_max: int | None
    taxes_fee: Decimal | None
    total_cost: Decimal | None
    tracking: bool | None
    collected_at: datetime


@dataclass
class PageResult:
    items: list[DiscoveredProduct]
    next_cursor: str | None
    total: int | None


@runtime_checkable
class Provider(Protocol):
    name: str

    def health(self) -> ProviderHealth: ...

    def capabilities(self) -> list[Operation]: ...
