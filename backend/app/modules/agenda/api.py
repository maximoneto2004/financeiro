"""Agenda API: Google connection, calendars to show, events by day."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import select

from app import clock
from app.api.deps import SessionDep
from app.config import get_settings
from app.modules.agenda import google
from app.modules.agenda.models import Calendar
from app.modules.agenda.sync import events_between, last_sync, make_client, source, sync_agenda

router = APIRouter(prefix="/api/agenda", tags=["agenda"])


class CalendarOut(BaseModel):
    id: int
    name: str
    color: str | None
    primary: bool
    selected: bool


class StatusOut(BaseModel):
    configured: bool  # Google OAuth client in .env
    connected: bool  # events are coming in (iCal links or Google)
    source: str | None  # "ics" | "google" | None
    ics_count: int
    last_sync: str | None
    redirect_uri: str
    calendars: list[CalendarOut]


@router.get("/status", response_model=StatusOut)
def status(session: SessionDep) -> StatusOut:
    settings = get_settings()
    cals = session.scalars(select(Calendar).order_by(Calendar.primary.desc(), Calendar.name))
    return StatusOut(
        configured=settings.google_configured,
        connected=source(session, settings) is not None,
        source=source(session, settings),
        ics_count=len(settings.agenda_ics_urls),
        last_sync=last_sync(session),
        redirect_uri=google.redirect_uri(settings),
        calendars=[CalendarOut.model_validate(c, from_attributes=True) for c in cals],
    )


@router.get("/connect")
def connect(session: SessionDep) -> RedirectResponse:
    settings = get_settings()
    if not settings.google_configured:
        raise HTTPException(400, "Preencha GOOGLE_CLIENT_ID e GOOGLE_CLIENT_SECRET no .env")
    url = google.auth_url(session, settings)
    session.commit()
    return RedirectResponse(url)


@router.get("/oauth/callback")
def oauth_callback(
    session: SessionDep, code: str = "", state: str = "", error: str = ""
) -> RedirectResponse:
    settings = get_settings()
    back = settings.app_base_url.rstrip("/") + "/#/agenda"
    if error or not code:
        return RedirectResponse(f"{back}?erro=cancelado")
    try:
        google.finish_auth(session, settings, code, state)
        session.commit()
        client = google.CalendarClient(session, settings)
        try:
            sync_agenda(session, client, settings)
        finally:
            client.close()
    except google.GoogleError:
        session.rollback()
        return RedirectResponse(f"{back}?erro=google")
    return RedirectResponse(back)


@router.post("/disconnect", status_code=204)
def disconnect(session: SessionDep) -> None:
    google.disconnect(session)
    session.commit()


class SyncOut(BaseModel):
    calendars: int
    events: int


@router.post("/sync", response_model=SyncOut)
def sync_now(session: SessionDep) -> SyncOut:
    settings = get_settings()
    client = make_client(session, settings)
    if client is None:
        raise HTTPException(400, "Conecte o Google Agenda primeiro")
    try:
        result = sync_agenda(session, client, settings)
    except google.GoogleError as exc:
        session.rollback()
        raise HTTPException(502, str(exc)) from exc
    finally:
        client.close()
    return SyncOut(calendars=result.calendars, events=result.events)


class CalendarPatch(BaseModel):
    selected: bool


@router.patch("/calendars/{calendar_id}", response_model=CalendarOut)
def update_calendar(calendar_id: int, body: CalendarPatch, session: SessionDep) -> Calendar:
    cal = session.get(Calendar, calendar_id)
    if cal is None:
        raise HTTPException(404, "Agenda não encontrada")
    cal.selected = body.selected
    session.commit()
    return cal


class EventOut(BaseModel):
    id: int
    calendar: str
    color: str | None
    title: str
    location: str | None
    all_day: bool
    start: str  # local ISO datetime, or date for all-day events
    end: str
    start_date: date
    end_date: date
    html_link: str | None


@router.get("/events", response_model=list[EventOut])
def list_events(session: SessionDep, start: date | None = None, days: int = 7) -> list[EventOut]:
    tz = ZoneInfo(get_settings().timezone)
    first = start or clock.today()
    last = first + timedelta(days=max(1, min(days, 92)) - 1)
    names = {c.id: (c.name, c.color) for c in session.scalars(select(Calendar))}

    def local(value: datetime | None, fallback: date) -> str:
        return value.astimezone(tz).isoformat() if value else fallback.isoformat()

    return [
        EventOut(
            id=e.id,
            calendar=names.get(e.calendar_id, ("", None))[0],
            color=names.get(e.calendar_id, ("", None))[1],
            title=e.title,
            location=e.location,
            all_day=e.all_day,
            start=local(e.start_at, e.start_date),
            end=local(e.end_at, e.end_date),
            start_date=e.start_date,
            end_date=e.end_date,
            html_link=e.html_link,
        )
        for e in events_between(session, first, last)
    ]
