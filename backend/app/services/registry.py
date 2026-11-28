"""Registro de provedores. Cada processo mantém instâncias próprias (token CJ só em memória)."""

from __future__ import annotations

import sqlite3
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
        # razão de reservas em arquivo SQLite próprio: compartilhado entre processos e fora da transação longa
        # do pipeline (que segura o lock de escrita do banco principal). Ignorado pelo Git (data/*.db-*).
        self.ledger_path = Path(f"{db_path}-cjbudget")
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

    def _recorded_today(self) -> int:
        start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
        with session_scope(self.db_path) as db:
            stored = int(db.scalar(select(func.coalesce(func.sum(ProviderUsage.points), 0)).where(
                ProviderUsage.provider == self.provider, ProviderUsage.ts >= start)) or 0)
        with self._lock:
            return stored + sum(r.points for r in self._buffer)

    def _ledger(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.ledger_path, timeout=30, isolation_level=None)
        conn.execute("CREATE TABLE IF NOT EXISTS reservations (provider TEXT NOT NULL, day TEXT NOT NULL, "
                     "points INTEGER NOT NULL, PRIMARY KEY (provider, day))")
        return conn

    def _reserved_today(self, conn: sqlite3.Connection, day: str) -> int:
        row = conn.execute("SELECT points FROM reservations WHERE provider = ? AND day = ?",
                           (self.provider, day)).fetchone()
        return int(row[0]) if row else 0

    def spent_today(self) -> int:
        """Pontos de hoje (UTC): o maior entre o uso gravado e as reservas feitas por qualquer processo."""
        day = datetime.now(UTC).date().isoformat()
        conn = self._ledger()
        try:
            reserved = self._reserved_today(conn, day)
        finally:
            conn.close()
        return max(self._recorded_today(), reserved)

    def reserve(self, points: int, budget: int) -> bool:
        """Reserva `points` de forma atômica entre processos (BEGIN IMMEDIATE). False se estouraria o orçamento.

        Conservador: a reserva fica mesmo se a chamada falhar depois (nunca subestima o gasto)."""
        day = datetime.now(UTC).date().isoformat()
        recorded = self._recorded_today()
        conn = self._ledger()
        try:
            conn.execute("BEGIN IMMEDIATE")
            used = max(self._reserved_today(conn, day), recorded)
            if used + points > budget:
                conn.execute("ROLLBACK")
                return False
            conn.execute("INSERT INTO reservations (provider, day, points) VALUES (?, ?, ?) "
                         "ON CONFLICT (provider, day) DO UPDATE SET points = excluded.points",
                         (self.provider, day, used + points))
            conn.execute("COMMIT")
            return True
        finally:
            conn.close()


class Registry:
    def __init__(self, settings: Settings, db_path: Path | str):
        self.settings = settings
        self.cj_usage = UsageRecorder(db_path, "cj")
        self.cj = CjProvider(api_key=settings.cj_api_key.get_secret_value(), enabled=settings.cj_enabled,
                             base_url=settings.cj_base_url, timeout=settings.cj_timeout_seconds,
                             daily_points_budget=settings.cj_daily_points_budget,
                             points_spent_today=self.cj_usage.spent_today, reserve_points=self.cj_usage.reserve,
                             on_usage=self.cj_usage)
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
