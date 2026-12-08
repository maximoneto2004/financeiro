"""Agenda sections: tomorrow in the daily report, the coming week in the weekly one."""

from __future__ import annotations

import re
from datetime import timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.config import get_settings
from app.modules.agenda.models import Event
from app.modules.agenda.sync import events_between, source
from app.reports.blocks import Note, ReportContext, ReportKind, Section, Table

WEEKDAYS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")


# Two or more capitalized words in a row ("João Pedro Silva", "Maria da Costa").
_NAME = re.compile(r"\b([A-ZÀ-Ý][a-zà-ÿ]+)((?:\s+(?:d[aeo]s?\s+)?[A-ZÀ-Ý][a-zà-ÿ]+)+)\b")


def short_title(title: str) -> str:
    """The report goes to WhatsApp: full names become "João S." and long titles are cut."""

    def shorten(m: re.Match[str]) -> str:
        last = m.group(2).split()[-1]
        return f"{m.group(1)} {last[0]}."

    first, _, rest = title.strip().partition(" ")  # a title's first word is not a name
    text = f"{first} {_NAME.sub(shorten, rest)}".strip()
    return text if len(text) <= 48 else text[:47].rstrip() + "…"


def _when(e: Event, tz: ZoneInfo) -> str:
    if e.all_day or e.start_at is None:
        return "dia todo"
    start = e.start_at.astimezone(tz)
    return f"{start:%H:%M}"


def report_sections(session: Session, ctx: ReportContext) -> list[Section]:
    if ctx.kind is ReportKind.MONTHLY or source(session, get_settings()) is None:
        return []  # nothing to say before Google is connected
    tz = ZoneInfo(get_settings().timezone)
    first = ctx.end  # the day after the period: what comes next
    last = first + timedelta(days=0 if ctx.kind is ReportKind.DAILY else 6)
    events = events_between(session, first, last)
    title = "Agenda de amanhã" if ctx.kind is ReportKind.DAILY else "Agenda da próxima semana"
    if not events:
        return [Section(title, [Note("Nada marcado.")])]
    rows = [
        [
            f"{WEEKDAYS[e.start_date.weekday()]} {e.start_date:%d/%m}",
            _when(e, tz),
            short_title(e.title),
        ]
        for e in events[:25]
    ]
    return [Section(title, [Table(["Dia", "Hora", "Compromisso"], rows, "LLL")])]
