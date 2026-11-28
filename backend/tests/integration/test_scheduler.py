from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.db.session import session_scope
from app.jobs.scheduler import build_trigger, needs_recovery, previous_fire_time, run_scheduled
from app.models import JobRun
from app.services.app_config import load_config, save_config

TZ = ZoneInfo("America/Recife")


def test_trigger_timezone_0600_recife():
    trig = build_trigger("0 6 * * *", "America/Recife")
    nxt = trig.get_next_fire_time(None, datetime(2026, 11, 28, 7, 0, tzinfo=TZ))
    assert nxt == datetime(2026, 11, 29, 6, 0, tzinfo=TZ)
    assert nxt.astimezone(ZoneInfo("UTC")).hour == 9  # Recife = UTC-3, sem horário de verão


def test_previous_fire_time():
    trig = build_trigger("0 6 * * *", "America/Recife")
    assert previous_fire_time(trig, datetime(2026, 11, 28, 8, 0, tzinfo=TZ)) == datetime(2026, 11, 28, 6, 0, tzinfo=TZ)


def test_recovery_only_within_grace_and_once(settings):
    now = datetime.now(TZ).replace(hour=8, minute=0, second=0, microsecond=0)
    if now > datetime.now(TZ):
        now -= timedelta(days=1)
    assert needs_recovery(settings, now=now) is not None
    assert needs_recovery(settings, now=now.replace(hour=23)) is None  # fora da janela de 12h
    with session_scope(settings.active_db_path) as db:
        db.add(JobRun(trigger="scheduled", status="completed", params={},
                      created_at=(now.replace(hour=6) + timedelta(minutes=1)).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)))
    assert needs_recovery(settings, now=now) is None


def test_disabled_schedule_skips(settings):
    with session_scope(settings.active_db_path) as db:
        save_config(db, load_config(db).model_copy(update={"schedule_enabled": False}))
    assert run_scheduled(settings) == "skipped"
    assert needs_recovery(settings) is None


def test_skips_when_run_active(settings):
    from app.jobs import locks

    with session_scope(settings.active_db_path) as db:
        run = JobRun(trigger="manual", status="running", params={})
        db.add(run)
        db.flush()
        assert locks.acquire(db, "research", f"{locks.owner_id()}:run{run.id}")  # dono vivo (este processo)
    assert run_scheduled(settings) == "skipped"


def test_scheduled_run_executes_and_finishes(settings):
    status = run_scheduled(settings)
    assert status in ("completed", "partial")
    with session_scope(settings.active_db_path) as db:
        assert db.query(JobRun).filter(JobRun.trigger == "scheduled").count() == 1


def test_unsupported_market_rejected_in_config(settings):
    import pytest

    with session_scope(settings.active_db_path) as db:
        cfg = load_config(db)
        with pytest.raises(ValueError, match="sem metadados"):
            save_config(db, cfg.model_copy(update={"countries": ["US", "JP"]}))


def test_schedule_reload_applies_saved_cron_and_timezone(settings):
    from apscheduler.schedulers.background import BackgroundScheduler

    from app.jobs.scheduler import sync_schedule

    with session_scope(settings.active_db_path) as db:
        cfg = load_config(db)
    sched = BackgroundScheduler(timezone=ZoneInfo(cfg.timezone))
    sched.add_job(lambda: None, build_trigger(cfg.schedule_cron, cfg.timezone), id="daily-research")
    sched.start(paused=True)
    try:
        current = {"cron": cfg.schedule_cron, "tz": cfg.timezone}
        assert sync_schedule(sched, settings, current) is False
        with session_scope(settings.active_db_path) as db:
            save_config(db, load_config(db).model_copy(update={"schedule_cron": "30 7 * * *", "timezone": "Europe/Lisbon"}))
        assert sync_schedule(sched, settings, current) is True
        trig = sched.get_job("daily-research").trigger
        assert str(trig.timezone) == "Europe/Lisbon" and current == {"cron": "30 7 * * *", "tz": "Europe/Lisbon"}
        assert "hour='7'" in str(trig) and "minute='30'" in str(trig)
    finally:
        sched.shutdown(wait=False)


def test_invalid_cron_or_timezone_rejected_before_saving(settings):
    import pytest

    with session_scope(settings.active_db_path) as db:
        cfg = load_config(db)
        for bad in ({"schedule_cron": "99 99 * * *"}, {"timezone": "Mars/Olympus"}):
            with pytest.raises(ValueError):
                save_config(db, cfg.model_copy(update=bad))
        assert load_config(db).schedule_cron == cfg.schedule_cron
