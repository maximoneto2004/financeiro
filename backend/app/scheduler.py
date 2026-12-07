"""Shared background scheduler. Modules register their jobs through `Module.register_jobs`."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler

from app.config import Settings

if TYPE_CHECKING:
    from app.modules import Module

_scheduler: Any = None


def get_scheduler() -> Any:
    return _scheduler


def start_scheduler(settings: Settings, modules: Iterable[Module]) -> None:
    global _scheduler
    if _scheduler is not None or not settings.scheduler_enabled:
        return
    scheduler = BackgroundScheduler(timezone=ZoneInfo(settings.timezone))
    for module in modules:
        if module.register_jobs:
            module.register_jobs(scheduler, settings)
    from app.reports.jobs import register_report_jobs

    register_report_jobs(scheduler, settings)
    scheduler.start()
    _scheduler = scheduler


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
