"""Registro de provedores. Cada processo mantém instâncias próprias (token CJ só em memória)."""

from __future__ import annotations

import threading
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import func, select

from app.core.config import Settings
from app.db.session import session_scope
from app.models import ProviderUsage
from app.providers.base import ProviderHealth, ProviderState
from app.providers.cj import CjProvider
from app.providers.fx_bcb import BcbPtaxProvider
from app.providers.manual import manual_sources


class UsageRecorder:
    """Registra consumo por chamada. Durante uma execução (run_id definido) acumula em memória e o pipeline
    grava na própria transação (evita 'database is locked' com duas conexões escrevendo no SQLite)."""

    def __init__(self, db_path: Path | str, provider: str):
        self.db_path = db_path
        self.provider = provider
        self.run_id: int | None = None
        self._buffer: list[ProviderUsage] = []
        self._lock = threading.Lock()

    def __call__(self, op: str, http_status: int | None, api_code: str | None, points: int, ms: int, ok: bool) -> None:
        rec = ProviderUsage(provider=self.provider, operation=op, run_id=self.run_id, http_status=http_status,
                            api_code=api_code, points=points, duration_ms=ms, ok=ok)
        if self.run_id is not None:
            with self._lock:
                self._buffer.append(rec)
            return
        with session_scope(self.db_path) as db:
            db.add(rec)

    def flush_into(self, db) -> None:  # noqa: ANN001
        with self._lock:
            pending, self._buffer = self._buffer, []
        for rec in pending:
            db.add(rec)

    def spent_today(self) -> int:
        start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
        with session_scope(self.db_path) as db:
            stored = int(db.scalar(select(func.coalesce(func.sum(ProviderUsage.points), 0)).where(
                ProviderUsage.provider == self.provider, ProviderUsage.ts >= start)) or 0)
        with self._lock:
            return stored + sum(r.points for r in self._buffer)


class Registry:
    def __init__(self, settings: Settings, db_path: Path | str):
        self.settings = settings
        self.cj_usage = UsageRecorder(db_path, "cj")
        self.cj = CjProvider(api_key=settings.cj_api_key.get_secret_value(), enabled=settings.cj_enabled,
                             base_url=settings.cj_base_url, timeout=settings.cj_timeout_seconds,
                             daily_points_budget=settings.cj_daily_points_budget,
                             points_spent_today=self.cj_usage.spent_today, on_usage=self.cj_usage)
        self.fx = BcbPtaxProvider(enabled=settings.fx_bcb_enabled)
        self.manual = manual_sources(settings)

    def health(self) -> list[dict]:
        csv = ProviderHealth("csv_import", ProviderState.READY, "Importação CSV local com validação por linha",
                             ["csv_import"], live_validated=True, fallback=None)
        items = [self.cj.health(), self.fx.health(), csv] + [m.health() for m in self.manual]
        return [h.to_dict() for h in items]


_lock = threading.Lock()
_registries: dict[str, Registry] = {}


def get_registry(settings: Settings) -> Registry:
    key = str(settings.active_db_path)
    with _lock:
        if key not in _registries:
            _registries[key] = Registry(settings, settings.active_db_path)
        return _registries[key]


def reset_registries() -> None:
    with _lock:
        _registries.clear()
