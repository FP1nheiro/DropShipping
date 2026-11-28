"""Câmbio de referência BCB PTAX (API OData pública e gratuita do Banco Central do Brasil).

Usa o boletim de Fechamento (cotacaoVenda) do último dia útil disponível na janela.
Taxa de referência ≠ taxa de liquidação: spread efetivo é configurado separadamente.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

import httpx

from app.providers.base import Operation, ProviderHealth, ProviderState, ProviderUnavailable
from app.providers.http import CircuitBreaker, send_with_retry

NAME = "bcb_ptax"
BASE = "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata"
DOCS = ["https://dadosabertos.bcb.gov.br/dataset/taxas-de-cambio-todos-os-boletins-diarios"]
SUPPORTED = ("USD", "EUR", "GBP", "CAD", "AUD", "NZD", "CHF")


@dataclass
class PtaxRate:
    currency: str
    brl_per_unit: Decimal
    rate_date: date
    bulletin: str
    source_url: str


class BcbPtaxProvider:
    name = NAME

    def __init__(self, enabled: bool = True, transport: httpx.BaseTransport | None = None, timeout: float = 15.0):
        self.enabled = enabled
        self._client = httpx.Client(timeout=timeout, transport=transport)
        self._breaker = CircuitBreaker(threshold=3)
        self._live_ok = False
        self._last_error: str | None = None

    def capabilities(self) -> list[Operation]:
        return [Operation.FX_RATES]

    def health(self) -> ProviderHealth:
        caps = [c.value for c in self.capabilities()]
        if not self.enabled:
            return ProviderHealth(NAME, ProviderState.DISABLED, "FX_BCB_ENABLED=false", caps, docs_urls=DOCS,
                                  fallback="Importação CSV de câmbio")
        if self._last_error:
            return ProviderHealth(NAME, ProviderState.ERROR, self._last_error, caps, live_validated=self._live_ok,
                                  docs_urls=DOCS, fallback="Importação CSV de câmbio")
        return ProviderHealth(NAME, ProviderState.READY,
                              "API pública sem credencial" + ("" if self._live_ok else " (ainda sem resposta real nesta sessão)"),
                              caps, live_validated=self._live_ok, docs_urls=DOCS, docs_verified_at="2026-11-28",
                              fallback="Importação CSV de câmbio")

    def fetch_latest(self, currency: str, on_or_before: date, lookback_days: int = 7) -> PtaxRate | None:
        if not self.enabled:
            raise ProviderUnavailable(ProviderState.DISABLED, "BCB PTAX desativado")
        cur = currency.upper()
        if cur not in SUPPORTED:
            raise ValueError(f"moeda não suportada pelo adaptador PTAX: {cur}")
        start = on_or_before - timedelta(days=lookback_days)
        url = (f"{BASE}/CotacaoMoedaPeriodo(moeda=@moeda,dataInicial=@dataInicial,dataFinalCotacao=@dataFinalCotacao)")
        params = {"@moeda": f"'{cur}'", "@dataInicial": f"'{start:%m-%d-%Y}'",
                  "@dataFinalCotacao": f"'{on_or_before:%m-%d-%Y}'", "$format": "json"}
        req = self._client.build_request("GET", url, params=params)
        try:
            resp = send_with_retry(self._client, req, breaker=self._breaker)
            if resp.status_code != 200:
                raise ProviderUnavailable(ProviderState.ERROR, f"BCB PTAX HTTP {resp.status_code}")
            payload = json.loads(resp.text, parse_float=Decimal)
        except ProviderUnavailable as exc:
            self._last_error = exc.message
            raise
        except json.JSONDecodeError as exc:
            self._last_error = "BCB PTAX: resposta inválida"
            raise ProviderUnavailable(ProviderState.ERROR, self._last_error) from exc
        rows = [r for r in payload.get("value", []) if r.get("tipoBoletim") == "Fechamento"]
        if not rows:
            return None
        row = max(rows, key=lambda r: r["dataHoraCotacao"])
        self._live_ok = True
        self._last_error = None
        when = datetime.strptime(row["dataHoraCotacao"][:10], "%Y-%m-%d").date()
        return PtaxRate(cur, Decimal(str(row["cotacaoVenda"])), when, "Fechamento", str(resp.request.url))
