"""Periodic agenda refresh."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from app.config import Settings, get_settings
from app.db import SessionLocal
from app.modules.agenda import google
from app.modules.agenda.sync import make_client, sync_agenda

log = logging.getLogger(__name__)


def agenda_job() -> None:
    settings = get_settings()
    with SessionLocal() as session:
        client = make_client(session, settings)
        if client is None:
            return
        try:
            sync_agenda(session, client, settings)
        except google.GoogleError as exc:
            session.rollback()
            log.warning("Agenda sync failed: %s", type(exc).__name__)
        finally:
            client.close()


def register_jobs(scheduler: Any, settings: Settings) -> None:
    if not (settings.google_configured or settings.agenda_ics_urls):
        return
    scheduler.add_job(
        agenda_job,
        "interval",
        minutes=max(5, settings.agenda_sync_minutes),
        id="agenda-sync",
        next_run_time=datetime.now(UTC) + timedelta(seconds=20),  # fresh data soon after start
        coalesce=True,
        max_instances=1,
    )
