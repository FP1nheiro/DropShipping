"""Scheduler local dedicado (APScheduler 3.x, processo único).

- Cron configurável (padrão 06:00 America/Recife), lê config do banco a cada disparo.
- coalesce + max_instances=1: nunca dispara rajada de jobs perdidos.
- Recuperação: ao iniciar, se o último horário previsto (dentro da janela de graça) não teve execução,
  dispara UMA execução 'recovery'.
- O lock no banco impede concorrência com execuções manuais da API.
"""

from __future__ import annotations

import logging
import signal
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from apscheduler.schedulers.base import BaseScheduler
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select

from app.core.config import Settings
from app.db.migrate import upgrade
from app.db.session import session_scope
from app.jobs.pipeline import RunParams, create_run, execute_run, recover_abandoned_runs
from app.models import JobRun
from app.services.app_config import load_config
from app.services.registry import get_registry

log = logging.getLogger(__name__)
RECOVERY_GRACE = timedelta(hours=12)


def build_trigger(cron: str, tz: str) -> CronTrigger:
    return CronTrigger.from_crontab(cron, timezone=ZoneInfo(tz))


def previous_fire_time(trigger: CronTrigger, now: datetime, lookback: timedelta = timedelta(days=2)) -> datetime | None:
    t = trigger.get_next_fire_time(None, now - lookback)
    last = None
    while t is not None and t <= now:
        last = t
        t = trigger.get_next_fire_time(t, t + timedelta(seconds=1))
    return last


def needs_recovery(settings: Settings, now: datetime | None = None) -> datetime | None:
    with session_scope(settings.active_db_path) as db:
        cfg = load_config(db)
        if not cfg.schedule_enabled:
            return None
        trig = build_trigger(cfg.schedule_cron, cfg.timezone)
        now = now or datetime.now(ZoneInfo(cfg.timezone))
        prev = previous_fire_time(trig, now)
        if prev is None or now - prev > RECOVERY_GRACE:
            return None
        prev_utc = prev.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
        ran = db.scalar(select(JobRun.id).where(JobRun.trigger.in_(("scheduled", "recovery")),
                                                JobRun.created_at >= prev_utc - timedelta(minutes=5)).limit(1))
        return None if ran else prev


def run_scheduled(settings: Settings, trigger_name: str = "scheduled", scheduled_for: datetime | None = None) -> str:
    with session_scope(settings.active_db_path) as db:
        cfg = load_config(db)
        if not cfg.schedule_enabled and trigger_name != "manual":
            log.info("agendamento desativado na configuração; ignorando disparo")
            return "skipped"
        recover_abandoned_runs(db)
        active = db.scalar(select(JobRun).where(JobRun.status.in_(("queued", "running"))).limit(1))
        if active:
            log.warning("execução já ativa; disparo ignorado", extra={"ctx": {"run_id": active.id}})
            return "skipped"
        run = create_run(db, cfg, RunParams.from_request(cfg, None), trigger_name,
                         scheduled_for.astimezone(ZoneInfo("UTC")).replace(tzinfo=None) if scheduled_for else None)
        db.commit()
        run_id = run.id
    return execute_run(run_id, settings, get_registry(settings))


RELOAD_MINUTES = 5


def sync_schedule(sched: BaseScheduler, settings: Settings, current: dict[str, str]) -> bool:
    """Aplica mudanças de `schedule_cron`/`timezone` salvas em Settings sem reiniciar o processo.

    Retorna True se o gatilho foi reconstruído. Config inválida mantém o gatilho atual (e loga).
    """
    try:
        with session_scope(settings.active_db_path) as db:
            cfg = load_config(db)
        if cfg.schedule_cron == current["cron"] and cfg.timezone == current["tz"]:
            return False
        trigger = build_trigger(cfg.schedule_cron, cfg.timezone)
    except Exception as exc:  # noqa: BLE001 - nunca derrubar o scheduler por config inválida
        log.error("falha ao recarregar agenda; mantendo a atual", extra={"ctx": {"error": str(exc)}})
        return False
    sched.reschedule_job("daily-research", trigger=trigger)
    current.update(cron=cfg.schedule_cron, tz=cfg.timezone)
    job = sched.get_job("daily-research")
    log.info("agenda atualizada", extra={"ctx": {"cron": cfg.schedule_cron, "tz": cfg.timezone,
                                                 "next": str(getattr(job, "next_run_time", None))}})
    return True


def serve(settings: Settings) -> None:
    upgrade(settings.active_db_path)
    with session_scope(settings.active_db_path) as db:
        recover_abandoned_runs(db)
        cfg = load_config(db)
    sched = BlockingScheduler(timezone=ZoneInfo(cfg.timezone),
                              job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 3600})
    sched.add_job(run_scheduled, build_trigger(cfg.schedule_cron, cfg.timezone), args=[settings], id="daily-research",
                  replace_existing=True)
    current = {"cron": cfg.schedule_cron, "tz": cfg.timezone}

    def _reload() -> None:
        sync_schedule(sched, settings, current)

    sched.add_job(_reload, "interval", minutes=RELOAD_MINUTES, id="config-reload", replace_existing=True)
    missed = needs_recovery(settings)
    if missed:
        log.warning("execução agendada perdida; disparando uma recuperação", extra={"ctx": {"missed": str(missed)}})
        sched.add_job(run_scheduled, args=[settings, "recovery", missed], id="recovery")

    def _stop(*_: object) -> None:
        sched.shutdown(wait=False)

    signal.signal(signal.SIGINT, _stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _stop)
    job = sched.get_job("daily-research")
    log.info("scheduler iniciado", extra={"ctx": {"cron": cfg.schedule_cron, "tz": cfg.timezone,
                                                  "next": str(getattr(job, "next_run_time", None))}})
    print(f"Scheduler ativo: '{cfg.schedule_cron}' ({cfg.timezone}). Ctrl+C para parar.", flush=True)
    sched.start()
