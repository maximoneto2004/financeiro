"""Daily automatic sync (APScheduler) plus a catch-up run when the computer was off."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from app.config import Settings, get_settings
from app.db import SessionLocal
from app.sync import MIN_INTERVAL, SyncBusyError, last_success, make_client, run_sync

log = logging.getLogger(__name__)

DAILY_JOB_ID = "daily-sync"
CATCH_UP_DELAY = timedelta(seconds=60)

_scheduler: Any = None


def sync_job() -> None:
    settings = get_settings()
    if not settings.pluggy_configured:
        return
    client = make_client(settings)
    try:
        with SessionLocal() as session:
            run_sync(session, client, settings)
    except SyncBusyError:
        log.info("Scheduled sync skipped: another sync is running")
    except Exception:  # never let the scheduler thread die
        log.exception("Scheduled sync failed")
    finally:
        client.close()


def start_scheduler(settings: Settings) -> None:
    global _scheduler
    if _scheduler is not None or not settings.scheduler_enabled:
        return
    tz = ZoneInfo(settings.timezone)
    scheduler = BackgroundScheduler(timezone=tz)
    scheduler.add_job(
        sync_job,
        CronTrigger(hour=settings.sync_hour, minute=0, timezone=tz),
        id=DAILY_JOB_ID,
        coalesce=True,
        misfire_grace_time=3600,
    )
    if settings.pluggy_configured:
        with SessionLocal() as session:
            previous = last_success(session)
        stale = previous is None or datetime.now(UTC) - _aware(previous.started_at) > MIN_INTERVAL
        if stale:
            scheduler.add_job(sync_job, "date", run_date=datetime.now(tz) + CATCH_UP_DELAY)
    scheduler.start()
    _scheduler = scheduler


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None


def next_run_at() -> datetime | None:
    if _scheduler is None:
        return None
    job = _scheduler.get_job(DAILY_JOB_ID)
    return job.next_run_time if job else None


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)
