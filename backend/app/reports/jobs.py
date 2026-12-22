"""Scheduled reports, at the times set in .env (local time)."""

from __future__ import annotations

import logging
from typing import Any
from zoneinfo import ZoneInfo

from apscheduler.triggers.cron import CronTrigger

from app.config import Settings
from app.db import SessionLocal
from app.modules import enabled_modules
from app.reports.blocks import ReportKind
from app.reports.service import generate

log = logging.getLogger(__name__)


def report_job(kind: str) -> None:
    from app.config import get_settings

    settings = get_settings()
    for module in enabled_modules(settings):
        if module.refresh:
            module.refresh()
    with SessionLocal() as session:
        run = generate(session, settings, ReportKind(kind), trigger="schedule")
        log.info("Scheduled %s report: %s", kind, run.status)


def register_report_jobs(scheduler: Any, settings: Settings) -> None:
    tz = ZoneInfo(settings.timezone)
    triggers = {
        ReportKind.DAILY: CronTrigger(hour=settings.report_daily_hour, minute=0, timezone=tz),
        ReportKind.WEEKLY: CronTrigger(
            day_of_week=settings.report_weekly_day,
            hour=settings.report_weekly_hour,
            minute=5,
            timezone=tz,
        ),
        ReportKind.MONTHLY: CronTrigger(
            day=settings.report_monthly_day,
            hour=settings.report_monthly_hour,
            minute=10,
            timezone=tz,
        ),
    }
    for kind, trigger in triggers.items():
        if kind.value in settings.reports_auto_kinds:
            scheduler.add_job(
                report_job,
                trigger,
                args=[kind.value],
                id=f"report_{kind.value}",
                coalesce=True,
                misfire_grace_time=6 * 3600,
            )
