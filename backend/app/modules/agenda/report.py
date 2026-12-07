"""Agenda sections: tomorrow in the daily report, the coming week in the weekly one."""

from __future__ import annotations

from datetime import timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.config import get_settings
from app.modules.agenda import google
from app.modules.agenda.models import Event
from app.modules.agenda.sync import events_between
from app.reports.blocks import Note, ReportContext, ReportKind, Section, Table

WEEKDAYS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")


def _when(e: Event, tz: ZoneInfo) -> str:
    if e.all_day or e.start_at is None:
        return "dia todo"
    start = e.start_at.astimezone(tz)
    return f"{start:%H:%M}"


def report_sections(session: Session, ctx: ReportContext) -> list[Section]:
    if ctx.kind is ReportKind.MONTHLY or not google.connected(session):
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
            e.title,
        ]
        for e in events[:25]
    ]
    return [Section(title, [Table(["Dia", "Hora", "Compromisso"], rows, "LLL")])]
