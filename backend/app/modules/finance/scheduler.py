"""Finance jobs: daily Pluggy sync plus a catch-up run when the computer was off."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from apscheduler.triggers.cron import CronTrigger

from app.config import Settings, get_settings
from app.db import SessionLocal
from app.modules.finance.sync import (
    MIN_INTERVAL,
    SyncBusyError,
    last_success,
    make_client,
    run_sync,
)
from app.scheduler import get_scheduler

log = logging.getLogger(__name__)

DAILY_JOB_ID = "daily-sync"
WISE_JOB_ID = "wise-sync"
CATCH_UP_DELAY = timedelta(seconds=60)


def sync_job() -> None:
    settings = get_settings()
    if settings.inter_configured:
        _inter_job(settings)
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


def _inter_job(settings: Settings) -> None:
    from app.modules.finance.inter import run_inter_sync

    try:
        with SessionLocal() as session:
            run_inter_sync(session, settings)
    except Exception:  # the error is stored for the status screen
        log.warning("Scheduled Inter PJ sync failed")


def wise_job() -> None:
    from app.modules.finance.wise import run_wise_sync

    settings = get_settings()
    if not settings.wise_configured:
        return
    try:
        with SessionLocal() as session:
            run_wise_sync(session, settings)
    except Exception:  # the error is stored for the status screen
        log.warning("Scheduled Wise sync failed")


def register_jobs(scheduler: Any, settings: Settings) -> None:
    tz = ZoneInfo(settings.timezone)
    if settings.wise_configured:
        # Wise is real time (unlike Pluggy's daily refresh): read it every few hours.
        scheduler.add_job(
            wise_job,
            "interval",
            hours=max(settings.wise_sync_hours, 1),
            next_run_time=datetime.now(tz) + CATCH_UP_DELAY,
            id=WISE_JOB_ID,
            coalesce=True,
            misfire_grace_time=3600,
        )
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


def next_run_at() -> datetime | None:
    scheduler = get_scheduler()
    if scheduler is None:
        return None
    job = scheduler.get_job(DAILY_JOB_ID)
    return job.next_run_time if job else None


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)
