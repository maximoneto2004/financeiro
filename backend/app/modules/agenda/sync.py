"""Refresh the local copy of the user's calendars and the events of a rolling window."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import clock
from app.config import Settings
from app.core_models import AppMeta
from app.modules.agenda import google
from app.modules.agenda.google import CalendarClient
from app.modules.agenda.ics import IcsClient
from app.modules.agenda.models import Calendar, Event

log = logging.getLogger(__name__)

PAST_DAYS = 14
FUTURE_DAYS = 90
LAST_SYNC_KEY = "agenda_last_sync"


@dataclass
class SyncResult:
    calendars: int
    events: int


def _parse(raw: dict[str, Any], tz: ZoneInfo) -> dict[str, Any] | None:
    start, end = raw.get("start", {}), raw.get("end", {})
    if "date" in start:
        first = date.fromisoformat(start["date"])
        last = date.fromisoformat(end.get("date", start["date"])) - timedelta(days=1)
        return {
            "all_day": True,
            "start_at": None,
            "end_at": None,
            "start_date": first,
            "end_date": max(first, last),
        }
    if "dateTime" not in start:
        return None

    def instant(value: str) -> datetime:
        moment = datetime.fromisoformat(value)
        if moment.tzinfo is None:  # floating time in an iCal feed: the user's local time
            moment = moment.replace(tzinfo=tz)
        return moment.astimezone(UTC)

    begins = instant(start["dateTime"])
    ends = instant(end.get("dateTime", start["dateTime"]))
    return {
        "all_day": False,
        "start_at": begins,
        "end_at": ends,
        "start_date": begins.astimezone(tz).date(),
        "end_date": (ends - timedelta(seconds=1)).astimezone(tz).date()
        if ends > begins
        else begins.astimezone(tz).date(),
    }


def source(session: Session, settings: Settings) -> str | None:
    """Where events come from: the iCal links when set (simplest), else Google OAuth."""
    if settings.agenda_ics_urls:
        return "ics"
    if google.connected(session):
        return "google"
    return None


def make_client(session: Session, settings: Settings) -> CalendarClient | IcsClient | None:
    kind = source(session, settings)
    if kind == "ics":
        return IcsClient(settings.agenda_ics_urls)
    if kind == "google":
        return CalendarClient(session, settings)
    return None


def sync_agenda(
    session: Session, client: CalendarClient | IcsClient, settings: Settings
) -> SyncResult:
    tz = ZoneInfo(settings.timezone)
    known = {c.google_id: c for c in session.scalars(select(Calendar))}
    seen: set[str] = set()
    for raw in client.calendars():
        gid = raw["id"]
        seen.add(gid)
        cal = known.get(gid)
        if cal is None:
            # Calendars hidden in Google start unselected here too.
            cal = Calendar(google_id=gid, selected=bool(raw.get("selected", True)))
            session.add(cal)
            known[gid] = cal
        cal.name = raw.get("summaryOverride") or raw.get("summary") or gid
        cal.color = raw.get("backgroundColor")
        cal.primary = bool(raw.get("primary"))
    for gid, cal in list(known.items()):
        if gid not in seen:
            session.delete(cal)
            del known[gid]
    session.flush()

    today = clock.today()
    time_min = datetime.combine(today - timedelta(days=PAST_DAYS), datetime.min.time(), tz)
    time_max = datetime.combine(today + timedelta(days=FUTURE_DAYS), datetime.min.time(), tz)
    total = 0
    for cal in known.values():
        session.execute(delete(Event).where(Event.calendar_id == cal.id))
        if not cal.selected:
            continue
        for raw in client.events(cal.google_id, time_min.isoformat(), time_max.isoformat()):
            if raw.get("status") == "cancelled":
                continue
            when = _parse(raw, tz)
            if when is None:
                continue
            session.add(
                Event(
                    calendar_id=cal.id,
                    google_id=raw["id"],
                    title=(raw.get("summary") or "(sem título)")[:500],
                    location=(raw.get("location") or None) and raw["location"][:500],
                    description=raw.get("description"),
                    html_link=raw.get("htmlLink"),
                    **when,
                )
            )
            total += 1
    row = session.get(AppMeta, LAST_SYNC_KEY)
    stamp = datetime.now(UTC).isoformat(timespec="seconds")
    if row is None:
        session.add(AppMeta(key=LAST_SYNC_KEY, value=stamp))
    else:
        row.value = stamp
    session.commit()
    return SyncResult(len(known), total)


def last_sync(session: Session) -> str | None:
    row = session.get(AppMeta, LAST_SYNC_KEY)
    return row.value if row else None


def events_between(session: Session, first: date, last: date) -> list[Event]:
    """Events touching the local days [first, last], from selected calendars."""
    stmt = (
        select(Event)
        .join(Calendar)
        .where(Calendar.selected.is_(True), Event.start_date <= last, Event.end_date >= first)
        .order_by(Event.start_date, Event.all_day.desc(), Event.start_at)
    )
    return list(session.scalars(stmt))
