"""Adaptador oficial CJdropshipping API v2 — somente operações de CONSULTA.

Contrato conferido na documentação oficial em 28/11/2026 (docs/cj-contract-notes.md).
Estado: NÃO VALIDADO AO VIVO até uma resposta autenticada real ser registrada.
Nenhuma rota de pedido, carrinho, pagamento ou disputa é implementada aqui (por design).
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

from app.providers.base import (
    AuthError,
    DiscoveredProduct,
    Operation,
    PageResult,
    ProductDetail,
    ProviderHealth,
    ProviderState,
    ProviderUnavailable,
    QuotaExhausted,
    ShippingOption,
    ShippingRequest,
    VariantInfo,
)
from app.providers.http import CircuitBreaker, send_with_retry

log = logging.getLogger(__name__)

NAME = "cj"
DOCS = [
    "https://developers.cjdropshipping.com/en/api/api2/api/auth.html",
    "https://developers.cjdropshipping.com/en/api/api2/api/product.html",
    "https://developers.cjdropshipping.com/en/api/api2/api/logistic.html",
    "https://developers.cjdropshipping.com/en/api/api2/standard/points.html",
]
DOCS_VERIFIED_AT = "2026-11-28"

# Custo em pontos por chamada (tabela oficial de pontos).
POINTS = {
    "getAccessToken": 0, "refreshAccessToken": 0, "getCategory": 0,
    "listV2": 50, "query": 10, "freightCalculate": 10,
}
# Allowlist explícita: este adaptador só pode chamar estes paths.
ALLOWED_PATHS = {
    "/authentication/getAccessToken": ("POST", "getAccessToken"),
    "/authentication/refreshAccessToken": ("POST", "refreshAccessToken"),
    "/product/getCategory": ("GET", "getCategory"),
    "/product/listV2": ("GET", "listV2"),
    "/product/query": ("GET", "query"),
    "/logistic/freightCalculate": ("POST", "freightCalculate"),
}
AUTH_CODES = {1600001, 1600002, 1600003, 1600004, 1600005, 1600006, 1601000}
RATE_LIMIT_CODES = {1600200}
QUOTA_CODES = {1600201, 16900500, 429}
DISABLED_CODES = {1600014}
NOT_FOUND_CODES = {1602000, 1602001, 1602002, 1602003}

UsageHook = Callable[[str, int | None, str | None, int, int, bool], None]


@dataclass
class _Token:
    access: str
    refresh: str | None
    access_expiry: datetime | None


def _dec(v: Any) -> Decimal | None:
    if v is None or v == "":
        return None
    try:
        d = Decimal(str(v).strip())
    except InvalidOperation:
        return None
    return d if d.is_finite() else None


def parse_price_range(v: Any) -> tuple[Decimal | None, Decimal | None]:
    """sellPrice pode vir como '7.45' ou faixa '2.15-3.40' / '2.15 -- 3.40'."""
    if v is None:
        return None, None
    s = str(v).replace("--", "-").replace(" ", "")
    parts = [p for p in s.split("-") if p]
    vals = [d for d in (_dec(p) for p in parts) if d is not None]
    if not vals:
        return None, None
    return min(vals), max(vals)


def parse_aging(v: Any) -> tuple[int | None, int | None]:
    """logisticAging, ex.: '2-5' ou '7'."""
    if v is None:
        return None, None
    nums = []
    for p in str(v).replace(" ", "").split("-"):
        try:
            nums.append(int(p))
        except ValueError:
            continue
    if not nums:
        return None, None
    return min(nums), max(nums)


def _parse_dt(v: Any) -> datetime | None:
    if not v:
        return None
    try:
        dt = datetime.fromisoformat(str(v))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


class CjProvider:
    name = NAME

    def __init__(
        self,
        *,
        api_key: str,
        enabled: bool,
        base_url: str = "https://developers.cjdropshipping.com/api2.0/v1",
        timeout: float = 20.0,
        daily_points_budget: int = 5000,
        points_spent_today: Callable[[], int] = lambda: 0,
        reserve_points: Callable[[int, int], bool] | None = None,
        on_usage: UsageHook | None = None,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self._api_key = api_key.strip()
        self.enabled = enabled
        self.base_url = base_url.rstrip("/")
        self.daily_points_budget = daily_points_budget
        self._points_spent_today = points_spent_today
        self._reserve_points = reserve_points
        self._on_usage = on_usage
        self._sleep = sleep
        self._client = httpx.Client(timeout=httpx.Timeout(timeout, connect=10.0), transport=transport,
                                    headers={"User-Agent": "GlobalHunterAI/0.1 (local research tool)"})
        self._breaker = CircuitBreaker()
        self._token: _Token | None = None
        self._lock = threading.Lock()
        # serializa checagem de orçamento + envio: duas chamadas concorrentes não podem ler o mesmo saldo
        self._dispatch_lock = threading.RLock()
        self._last_points: dict[str, Any] | None = None
        self._last_error: str | None = None
        self._live_ok = False
        self._min_interval = 1.1  # respeita QPS conservador
        self._last_call = 0.0

    # ------------------------------------------------------------------ status
    def capabilities(self) -> list[Operation]:
        return [Operation.DISCOVER, Operation.GET_PRODUCT, Operation.GET_VARIANTS, Operation.QUOTE_SHIPPING]

    def health(self) -> ProviderHealth:
        caps = [c.value for c in self.capabilities()]
        common = dict(capabilities=caps, docs_verified_at=DOCS_VERIFIED_AT, docs_urls=DOCS,
                      live_validated=self._live_ok, fallback="Importação CSV de produtos/variantes e frete")
        quota = {"daily_points_budget": self.daily_points_budget, "spent_today": self._points_spent_today(),
                 "last_points_info": self._last_points}
        if not self.enabled:
            return ProviderHealth(NAME, ProviderState.DISABLED, "CJ_ENABLED=false", quota=quota, **common)
        if not self._api_key:
            return ProviderHealth(NAME, ProviderState.MISSING_CREDENTIALS,
                                  "Defina CJ_API_KEY no arquivo .env local (nunca no chat ou no Git).", quota=quota,
                                  **common)
        if self._points_spent_today() >= self.daily_points_budget:
            return ProviderHealth(NAME, ProviderState.QUOTA_EXHAUSTED, "Orçamento diário local de pontos atingido",
                                  quota=quota, **common)
        if self._last_error:
            return ProviderHealth(NAME, ProviderState.ERROR, self._last_error, quota=quota, **common)
        msg = ("Credencial presente; integração validada com resposta real." if self._live_ok
               else "Credencial presente; integração NÃO validada ao vivo (nenhuma resposta real registrada).")
        return ProviderHealth(NAME, ProviderState.READY, msg, quota=quota, **common)

    # ------------------------------------------------------------------ http
    def _ensure_usable(self) -> None:
        if not self.enabled:
            raise ProviderUnavailable(ProviderState.DISABLED, "CJ desativado (CJ_ENABLED=false)")
        if not self._api_key:
            raise ProviderUnavailable(ProviderState.MISSING_CREDENTIALS, "CJ_API_KEY ausente")

    def _call(self, path: str, *, params: dict | None = None, body: dict | None = None,
              auth: bool = True) -> Any:
        with self._dispatch_lock:
            return self._call_locked(path, params=params, body=body, auth=auth)

    def _call_locked(self, path: str, *, params: dict | None = None, body: dict | None = None,
                     auth: bool = True) -> Any:
        if path not in ALLOWED_PATHS:
            raise ValueError(f"path fora da allowlist de leitura: {path}")
        method, op = ALLOWED_PATHS[path]
        cost = POINTS[op]
        exhausted = f"orçamento diário local de pontos CJ atingido ({self.daily_points_budget})"
        if cost and self._points_spent_today() + cost > self.daily_points_budget:
            raise QuotaExhausted(exhausted)
        if cost and self._last_points and isinstance(self._last_points.get("remaining"), int) \
                and self._last_points["remaining"] < cost:
            raise QuotaExhausted("pontos CJ restantes insuficientes segundo pointsInfo")
        # reserva atômica entre processos (API e scheduler): a chamada só sai se os pontos couberem no orçamento
        if cost and self._reserve_points is not None and not self._reserve_points(cost, self.daily_points_budget):
            raise QuotaExhausted(exhausted)
        headers = {"Content-Type": "application/json"}
        if auth:
            headers["CJ-Access-Token"] = self._access_token()
        wait = self._min_interval - (time.monotonic() - self._last_call)
        if wait > 0:
            self._sleep(wait)
        req = self._client.build_request(method, f"{self.base_url}{path}", params=params,
                                         content=json.dumps(body) if body is not None else None, headers=headers)
        t0 = time.monotonic()
        http_status: int | None = None
        api_code: str | None = None
        ok = False
        try:
            resp = send_with_retry(self._client, req, breaker=self._breaker, sleep=self._sleep)
            http_status = resp.status_code
            try:
                payload = json.loads(resp.text, parse_float=Decimal)
            except json.JSONDecodeError as exc:
                raise ProviderUnavailable(ProviderState.ERROR, f"resposta não-JSON (HTTP {resp.status_code})") from exc
            code = payload.get("code")
            api_code = None if code is None else str(code)
            if isinstance(payload.get("pointsInfo"), dict):
                self._last_points = payload["pointsInfo"]
            if resp.status_code == 429 or code in QUOTA_CODES:
                raise QuotaExhausted(f"CJ: quota/pontos esgotados ({payload.get('message')})")
            if code in AUTH_CODES:
                self._token = None
                raise AuthError(f"CJ: autenticação falhou ({code}) — verifique CJ_API_KEY")
            if code in DISABLED_CODES:
                raise ProviderUnavailable(ProviderState.NEEDS_APPROVAL,
                                          "CJ: acesso à API desativado (1600014) — reative na página API da CJ")
            if code in RATE_LIMIT_CODES:
                raise ProviderUnavailable(ProviderState.ERROR, "CJ: limite de requisições (1600200)")
            if code in NOT_FOUND_CODES:
                ok = True
                return None
            if resp.status_code >= 400 or code != 200 or payload.get("result") is False:
                raise ProviderUnavailable(ProviderState.ERROR,
                                          f"CJ: erro {code} HTTP {resp.status_code}: {payload.get('message')}")
            ok = True
            self._live_ok = True
            self._last_error = None
            return payload.get("data")
        except AuthError as exc:
            self._last_error = exc.message
            raise
        finally:
            if self._on_usage:
                self._on_usage(op, http_status, api_code, cost if ok else 0,
                               int((time.monotonic() - t0) * 1000), ok)
            self._last_call = time.monotonic()

    def _access_token(self) -> str:
        with self._lock:
            now = datetime.now(UTC)
            if self._token and (self._token.access_expiry is None or self._token.access_expiry > now):
                return self._token.access
            if self._token and self._token.refresh:
                data = self._call("/authentication/refreshAccessToken",
                                  body={"refreshToken": self._token.refresh}, auth=False)
            else:
                self._ensure_usable()
                data = self._call("/authentication/getAccessToken", body={"apiKey": self._api_key}, auth=False)
            if not data or not data.get("accessToken"):
                raise AuthError("CJ: resposta de token sem accessToken")
            self._token = _Token(data["accessToken"], data.get("refreshToken"),
                                 _parse_dt(data.get("accessTokenExpiryDate")))
            return self._token.access

    # ------------------------------------------------------------------ operações
    def discover(self, keyword: str, cursor: str | None = None, *, size: int = 20,
                 country_code: str | None = None) -> PageResult:
        self._ensure_usable()
        page = int(cursor or 1)
        if not 1 <= page <= 1000:
            raise ValueError("page fora de 1..1000")
        params: dict[str, Any] = {"keyWord": keyword, "page": page, "size": max(1, min(size, 100)),
                                  "features": "enable_category"}
        if country_code:
            params["countryCode"] = country_code
        data = self._call("/product/listV2", params=params) or {}
        items: list[DiscoveredProduct] = []
        for block in data.get("content") or []:
            for p in block.get("productList") or []:
                lo, hi = parse_price_range(p.get("sellPrice"))
                pid = str(p.get("id") or "")
                if not pid:
                    continue
                items.append(DiscoveredProduct(
                    provider=NAME, external_id=pid, name=str(p.get("nameEn") or "").strip() or pid,
                    sku=p.get("sku"), category=p.get("threeCategoryName") or p.get("twoCategoryName"),
                    image_url=p.get("bigImage"), price_min=lo, price_max=hi, currency="USD",
                    source_url=f"https://cjdropshipping.com/product/-p-{pid}.html",
                    listed_num=p.get("listedNum") if isinstance(p.get("listedNum"), int) else None,
                    warehouse_inventory=p.get("warehouseInventoryNum")
                    if isinstance(p.get("warehouseInventoryNum"), int) else None,
                    raw_fields={k: p.get(k) for k in ("sku", "spu", "deliveryCycle", "saleStatus", "supplierName")},
                ))
        total_pages = data.get("totalPages")
        nxt = str(page + 1) if isinstance(total_pages, int) and page < total_pages else None
        return PageResult(items=items, next_cursor=nxt, total=data.get("totalRecords"))

    def get_product(self, pid: str) -> ProductDetail | None:
        self._ensure_usable()
        data = self._call("/product/query", params={"pid": pid})
        if not data:
            return None
        variants: list[VariantInfo] = []
        for v in data.get("variants") or []:
            invs = []
            for inv in v.get("inventories") or []:
                qty = inv.get("totalInventory")
                invs.append({"country_code": inv.get("countryCode"),
                             "quantity": int(qty) if isinstance(qty, int | Decimal) else None,
                             "cj_inventory": inv.get("cjInventory"), "factory_inventory": inv.get("factoryInventory")})
            variants.append(VariantInfo(
                external_variant_id=str(v.get("vid")), sku=str(v.get("variantSku") or v.get("vid")),
                name=v.get("variantNameEn"), attributes={"variantKey": v.get("variantKey")},
                price=_dec(v.get("variantSellPrice")), currency="USD", weight_g=_dec(v.get("variantWeight")),
                length_mm=_dec(v.get("variantLength")), width_mm=_dec(v.get("variantWidth")),
                height_mm=_dec(v.get("variantHeight")), inventories=invs,
            ))
        pro = data.get("productProEnSet")
        return ProductDetail(
            provider=NAME, external_id=str(data.get("pid") or pid), name=str(data.get("productNameEn") or pid),
            sku=data.get("productSku"), category=data.get("categoryName"), description=None,
            image_url=data.get("bigImage"), source_url=f"https://cjdropshipping.com/product/-p-{pid}.html",
            weight_g=_dec(data.get("productWeight")), variants=variants,
            logistics_attributes=list(pro) if isinstance(pro, list) else [],
        )

    def quote_shipping(self, req: ShippingRequest) -> list[ShippingOption]:
        """POST freightCalculate: consulta de preço, sem transação."""
        self._ensure_usable()
        if req.quantity < 1 or req.quantity > 100:
            raise ValueError("quantidade fora de 1..100")
        body: dict[str, Any] = {"startCountryCode": req.origin_country, "endCountryCode": req.dest_country,
                                "products": [{"quantity": req.quantity, "vid": req.external_variant_id}]}
        if req.postcode:
            body["zip"] = req.postcode
        data = self._call("/logistic/freightCalculate", body=body) or []
        now = datetime.now(UTC)
        out = []
        for o in data:
            price = _dec(o.get("logisticPrice"))
            if price is None:
                continue
            dmin, dmax = parse_aging(o.get("logisticAging"))
            out.append(ShippingOption(method=str(o.get("logisticName") or "desconhecido"), cost=price, currency="USD",
                                      days_min=dmin, days_max=dmax, taxes_fee=_dec(o.get("taxesFee")),
                                      total_cost=_dec(o.get("totalPostageFee")), tracking=None, collected_at=now))
        return out

    def close(self) -> None:
        self._client.close()
