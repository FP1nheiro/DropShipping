"""HTTP resiliente: timeouts, backoff exponencial com jitter, Retry-After, circuit breaker, sem retry infinito."""

from __future__ import annotations

import email.utils
import logging
import random
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

import httpx

from app.providers.base import AuthError, ProviderState, ProviderUnavailable

log = logging.getLogger(__name__)

RETRYABLE_STATUS = {429, 500, 502, 503, 504}
MAX_RETRY_AFTER_SECONDS = 60.0


@dataclass
class CircuitBreaker:
    threshold: int = 5
    cooldown_seconds: float = 120.0
    failures: int = 0
    opened_at: float | None = None
    clock: Callable[[], float] = field(default=time.monotonic)

    def allow(self) -> bool:
        if self.opened_at is None:
            return True
        if self.clock() - self.opened_at >= self.cooldown_seconds:
            self.opened_at = None  # half-open: permite uma tentativa
            self.failures = self.threshold - 1
            return True
        return False

    def success(self) -> None:
        self.failures = 0
        self.opened_at = None

    def failure(self) -> None:
        self.failures += 1
        if self.failures >= self.threshold:
            self.opened_at = self.clock()


def parse_retry_after(value: str | None) -> float | None:
    if not value:
        return None
    try:
        secs = float(value)
    except ValueError:
        try:
            dt = email.utils.parsedate_to_datetime(value)
        except (TypeError, ValueError):
            return None
        secs = (dt - datetime.now(UTC)).total_seconds()
    return max(0.0, min(secs, MAX_RETRY_AFTER_SECONDS))


def backoff_delay(attempt: int, base: float = 0.5, cap: float = 8.0, rng: random.Random | None = None) -> float:
    r = rng or random
    return r.uniform(0, min(cap, base * (2**attempt)))  # full jitter


def send_with_retry(
    client: httpx.Client,
    request: httpx.Request,
    *,
    breaker: CircuitBreaker,
    max_attempts: int = 3,
    sleep: Callable[[float], None] = time.sleep,
    idempotent: bool = True,
) -> httpx.Response:
    if not breaker.allow():
        raise ProviderUnavailable(ProviderState.ERROR, "circuit breaker aberto: muitas falhas recentes")
    attempts = max_attempts if idempotent else 1
    last_exc: Exception | None = None
    for attempt in range(attempts):
        try:
            resp = client.send(request)
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_exc = exc
            breaker.failure()
            log.warning("falha de transporte", extra={"ctx": {"url": str(request.url.copy_with(query=None)),
                                                             "attempt": attempt, "error": type(exc).__name__}})
            if attempt + 1 < attempts:
                sleep(backoff_delay(attempt))
            continue
        if resp.status_code in (401, 403):
            breaker.failure()
            raise AuthError(f"HTTP {resp.status_code}: credencial inválida ou sem permissão — requer intervenção")
        if resp.status_code in RETRYABLE_STATUS:
            breaker.failure()
            if attempt + 1 < attempts:
                ra = parse_retry_after(resp.headers.get("Retry-After"))
                sleep(ra if ra is not None else backoff_delay(attempt))
                continue
            return resp
        breaker.success()
        return resp
    raise ProviderUnavailable(ProviderState.ERROR, f"falha de rede após {attempts} tentativas: {last_exc!r}")
