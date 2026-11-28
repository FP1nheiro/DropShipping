"""Executor de pesquisas no processo da API (1 worker). O lock no banco impede concorrência entre processos."""

from __future__ import annotations

import logging
from concurrent.futures import Future, ThreadPoolExecutor

from app.core.config import Settings
from app.jobs.pipeline import execute_run
from app.services.registry import get_registry

log = logging.getLogger(__name__)
_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="research")


def submit(run_id: int, settings: Settings) -> Future:
    def _job() -> str:
        try:
            return execute_run(run_id, settings, get_registry(settings))
        except Exception:  # noqa: BLE001
            log.exception("erro inesperado no executor", extra={"ctx": {"run_id": run_id}})
            return "failed"

    return _executor.submit(_job)
