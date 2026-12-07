import json
import time
from datetime import date, timedelta
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.orm import Session

from app import clock
from app.config import Settings
from app.core_models import AppMeta
from app.modules.agenda import google
from app.modules.agenda.sync import events_between, sync_agenda

TODAY = date(2026, 12, 7)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clock, "today", lambda: TODAY)


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        google_client_id="client.apps.googleusercontent.com",
        google_client_secret=SecretStr("secret"),
        timezone="America/Fortaleza",
    )


class FakeGoogle:
    def __init__(self) -> None:
        self.token_calls: list[dict[str, list[str]]] = []
        self.refresh_fails = False

    def handler(self, request: httpx.Request) -> httpx.Response:
        if request.url.host == "oauth2.googleapis.com":
            body = parse_qs(request.content.decode())
            self.token_calls.append(body)
            if body["grant_type"] == ["refresh_token"] and self.refresh_fails:
                return httpx.Response(400, json={"error": "invalid_grant"})
            data = {"access_token": f"tok{len(self.token_calls)}", "expires_in": 3600}
            if body["grant_type"] == ["authorization_code"]:
                data["refresh_token"] = "refresh-1"
            return httpx.Response(200, json=data)
        assert request.headers["authorization"].startswith("Bearer tok")
        if request.url.path.endswith("/calendarList"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {"id": "me@example.com", "summary": "Pessoal", "primary": True},
                        {"id": "feriados", "summary": "Feriados", "selected": False},
                    ]
                },
            )
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "id": "e1",
                        "summary": "Dentista",
                        "start": {"dateTime": "2026-12-08T09:00:00-03:00"},
                        "end": {"dateTime": "2026-12-08T10:00:00-03:00"},
                    },
                    {
                        "id": "e2",
                        "summary": "Viagem",
                        "start": {"date": "2026-12-10"},
                        "end": {"date": "2026-12-13"},
                    },
                    {"id": "e3", "status": "cancelled"},
                ]
            },
        )


def _connect(session: Session, fake: FakeGoogle) -> httpx.Client:
    http = httpx.Client(transport=httpx.MockTransport(fake.handler))
    settings = _settings()
    url = google.auth_url(session, settings)
    params = parse_qs(urlparse(url).query)
    assert params["code_challenge_method"] == ["S256"] and params["access_type"] == ["offline"]
    assert params["redirect_uri"] == ["http://127.0.0.1:8000/api/agenda/oauth/callback"]
    google.finish_auth(session, settings, "code-1", params["state"][0], http)
    session.commit()
    assert "code_verifier" in fake.token_calls[0]
    return http


def test_connect_sync_and_read(session: Session) -> None:
    fake = FakeGoogle()
    http = _connect(session, fake)
    client = google.CalendarClient(session, _settings(), http)
    result = sync_agenda(session, client, _settings())
    assert result.calendars == 2 and result.events == 2  # hidden calendar not read
    events = events_between(session, TODAY, TODAY + timedelta(days=6))
    assert [e.title for e in events] == ["Dentista", "Viagem"]
    trip = events[1]
    assert trip.all_day and (trip.start_date, trip.end_date) == (
        date(2026, 12, 10),
        date(2026, 12, 12),
    )
    assert events_between(session, date(2026, 12, 12), date(2026, 12, 12))[0].title == "Viagem"


def test_bad_state_is_rejected(session: Session) -> None:
    google.auth_url(session, _settings())
    with pytest.raises(google.GoogleError):
        google.finish_auth(session, _settings(), "code", "wrong-state")


def test_refresh_and_revoked_token(session: Session) -> None:
    fake = FakeGoogle()
    http = _connect(session, fake)
    token = json.loads(session.get(AppMeta, google.TOKEN_KEY).value)  # type: ignore[union-attr]
    token["expires_at"] = time.time() - 1
    session.get(AppMeta, google.TOKEN_KEY).value = json.dumps(token)  # type: ignore[union-attr]
    session.commit()
    client = google.CalendarClient(session, _settings(), http)
    sync_agenda(session, client, _settings())
    assert fake.token_calls[-1]["grant_type"] == ["refresh_token"]

    fake.refresh_fails = True
    token = json.loads(session.get(AppMeta, google.TOKEN_KEY).value)  # type: ignore[union-attr]
    token["expires_at"] = time.time() - 1
    session.get(AppMeta, google.TOKEN_KEY).value = json.dumps(token)  # type: ignore[union-attr]
    session.commit()
    with pytest.raises(google.AuthExpired):
        sync_agenda(session, google.CalendarClient(session, _settings(), http), _settings())
    assert not google.connected(session)


def test_api_status_and_events(client: TestClient, session: Session) -> None:
    fake = FakeGoogle()
    http = _connect(session, fake)
    sync_agenda(session, google.CalendarClient(session, _settings(), http), _settings())
    status = client.get("/api/agenda/status").json()
    assert status["connected"] and len(status["calendars"]) == 2
    events: list[dict[str, Any]] = client.get("/api/agenda/events", params={"days": 7}).json()
    assert events[0]["title"] == "Dentista" and events[0]["start"].startswith("2026-12-08T09:00")
    assert client.post("/api/agenda/disconnect").status_code == 204
    assert client.get("/api/agenda/status").json()["connected"] is False


def test_report_shows_what_comes_next(session: Session) -> None:
    from app.modules.agenda.report import report_sections
    from app.reports.blocks import ReportContext, ReportKind, Table

    fake = FakeGoogle()
    http = _connect(session, fake)
    sync_agenda(session, google.CalendarClient(session, _settings(), http), _settings())
    daily = ReportContext(ReportKind.DAILY, TODAY, TODAY + timedelta(1), TODAY)
    section = report_sections(session, daily)[0]
    assert section.title == "Agenda de amanhã"
    table = section.blocks[0]
    assert isinstance(table, Table) and table.rows[0][1:] == ["09:00", "Dentista"]


def test_report_is_silent_until_google_is_connected(session: Session) -> None:
    from app.modules.agenda.report import report_sections
    from app.reports.blocks import ReportContext, ReportKind

    ctx = ReportContext(ReportKind.DAILY, TODAY, TODAY + timedelta(days=1), TODAY)
    assert report_sections(session, ctx) == []
