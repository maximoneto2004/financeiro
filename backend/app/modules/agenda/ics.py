"""Calendars from their "secret address in iCal format" (no Google Cloud project needed).

`IcsClient` exposes the same `calendars()` / `events()` shape as the Google API client, so
`sync.sync_agenda` works unchanged. The URLs are secrets: they never go to logs, errors or the
database (calendars are keyed by a hash of the URL).
"""

from __future__ import annotations

import hashlib
from datetime import date, datetime, timedelta
from typing import Any

import httpx
import icalendar
import recurring_ical_events

from app.modules.agenda.google import GoogleError


class IcsError(GoogleError):
    pass


def calendar_key(url: str) -> str:
    return "ics:" + hashlib.sha256(url.encode()).hexdigest()[:16]


def _text(value: Any) -> str | None:
    text = str(value).strip() if value is not None else ""
    return text or None


def _when(value: date | datetime) -> dict[str, str]:
    if isinstance(value, datetime):
        if value.tzinfo is None:  # "floating" time: treat as the user's local time later
            return {"dateTime": value.isoformat(), "floating": "1"}
        return {"dateTime": value.isoformat()}
    return {"date": value.isoformat()}


class IcsClient:
    def __init__(self, urls: list[str], http: httpx.Client | None = None):
        self.urls = urls
        self.http = http or httpx.Client(timeout=30, follow_redirects=True)
        self._own_http = http is None
        self._parsed: dict[str, icalendar.Calendar] = {}

    def close(self) -> None:
        if self._own_http:
            self.http.close()

    def _calendar(self, index: int) -> icalendar.Calendar:
        url = self.urls[index]
        if url not in self._parsed:
            fetch = "https://" + url[len("webcal://") :] if url.startswith("webcal://") else url
            try:
                response = self.http.get(fetch)
                response.raise_for_status()
                self._parsed[url] = icalendar.Calendar.from_ical(response.content)
            except httpx.HTTPStatusError as exc:
                code = exc.response.status_code
                raise IcsError(f"A agenda {index + 1} respondeu {code}: confira o link") from None
            except httpx.HTTPError:
                raise IcsError(f"Não consegui baixar a agenda {index + 1}") from None
            except ValueError:
                raise IcsError(f"A agenda {index + 1} não é um arquivo iCal válido") from None
        return self._parsed[url]

    def calendars(self) -> list[dict[str, Any]]:
        out = []
        for i, url in enumerate(self.urls):
            cal = self._calendar(i)
            name = _text(cal.get("X-WR-CALNAME")) or f"Agenda {i + 1}"
            out.append(
                {"id": calendar_key(url), "summary": name, "primary": i == 0, "selected": True}
            )
        return out

    def events(self, calendar_id: str, time_min: str, time_max: str) -> list[dict[str, Any]]:
        index = next(i for i, u in enumerate(self.urls) if calendar_key(u) == calendar_id)
        cal = self._calendar(index)
        start, end = datetime.fromisoformat(time_min), datetime.fromisoformat(time_max)
        out = []
        for ev in recurring_ical_events.of(cal).between(start, end):
            if str(ev.get("STATUS", "")).upper() == "CANCELLED":
                continue
            begin = ev.get("DTSTART")
            if begin is None:
                continue
            first = begin.dt
            stop = ev.get("DTEND")
            if stop is not None:
                last = stop.dt
            elif ev.get("DURATION") is not None:
                last = first + ev.get("DURATION").dt
            else:
                last = first + timedelta(days=1) if not isinstance(first, datetime) else first
            uid = _text(ev.get("UID")) or "sem-uid"
            out.append(
                {
                    "id": f"{uid}@{first.isoformat()}"[:300],
                    "summary": _text(ev.get("SUMMARY")),
                    "location": _text(ev.get("LOCATION")),
                    "description": _text(ev.get("DESCRIPTION")),
                    "start": _when(first),
                    "end": _when(last),
                }
            )
        return out
