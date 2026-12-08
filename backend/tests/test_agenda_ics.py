from datetime import date, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.orm import Session

from app import clock
from app.config import Settings, get_settings
from app.modules.agenda.ics import IcsClient, IcsError, calendar_key
from app.modules.agenda.models import Calendar
from app.modules.agenda.sync import events_between, sync_agenda

TODAY = date(2026, 12, 7)  # Monday
URL = "https://calendar.google.com/calendar/ical/fake%40example.com/private-abc123/basic.ics"

FEED = """BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Test//EN
X-WR-CALNAME:Pessoal
BEGIN:VEVENT
UID:gym-1
DTSTART;TZID=America/Fortaleza:20261130T070000
DTEND;TZID=America/Fortaleza:20261130T080000
RRULE:FREQ=WEEKLY;BYDAY=MO,WE
SUMMARY:Academia
END:VEVENT
BEGIN:VEVENT
UID:trip-1
DTSTART;VALUE=DATE:20261210
DTEND;VALUE=DATE:20261212
SUMMARY:Viagem
LOCATION:Recife
END:VEVENT
BEGIN:VEVENT
UID:dentist-1
DTSTART:20261208T140000
DTEND:20261208T150000
SUMMARY:Dentista
END:VEVENT
BEGIN:VEVENT
UID:gone-1
DTSTART:20261209T100000Z
DTEND:20261209T110000Z
STATUS:CANCELLED
SUMMARY:Cancelado
END:VEVENT
END:VCALENDAR
"""


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clock, "today", lambda: TODAY)


def _client(status: int = 200, body: str = FEED) -> IcsClient:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.scheme == "https"
        return httpx.Response(status, text=body)

    return IcsClient(
        [URL.replace("https://", "webcal://")], httpx.Client(transport=httpx.MockTransport(handler))
    )


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        timezone="America/Fortaleza",
        google_calendar_ics_urls=SecretStr(URL),
    )


def test_ics_feed_syncs_recurring_all_day_and_floating_events(session: Session) -> None:
    result = sync_agenda(session, _client(), _settings())
    cal = session.query(Calendar).one()
    assert cal.name == "Pessoal" and cal.google_id.startswith("ics:")
    assert URL not in cal.google_id  # the secret link is never stored
    events = events_between(session, TODAY, TODAY + timedelta(days=6))
    titles = [(e.start_date.isoformat(), e.title) for e in events]
    assert ("2026-12-07", "Academia") in titles and ("2026-12-09", "Academia") in titles
    assert "Cancelado" not in {e.title for e in events}
    trip = next(e for e in events if e.title == "Viagem")
    assert trip.all_day and trip.end_date == date(2026, 12, 11)  # DTEND is exclusive
    dentist = next(e for e in events if e.title == "Dentista")
    assert dentist.start_at is not None and dentist.start_at.hour == 17  # 14h local = 17h UTC
    assert result.events >= 3


def test_errors_never_show_the_secret_link() -> None:
    with pytest.raises(IcsError) as err:
        _client(status=404).calendars()
    assert "404" in str(err.value) and "private" not in str(err.value)
    with pytest.raises(IcsError):
        _client(body="not a calendar").calendars()


def test_status_prefers_ics_links(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "google_calendar_ics_urls", SecretStr(f"{URL}, "))
    status = client.get("/api/agenda/status").json()
    assert status["connected"] and status["source"] == "ics" and status["ics_count"] == 1
    assert URL not in str(status)
    assert calendar_key(URL) == calendar_key(URL)
