"""Journal in the weekly/monthly reports: only mood and how often you wrote, never the text."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.journal.models import Entry
from app.reports.blocks import Metric, Metrics, ReportContext, ReportKind, Section

MOODS = {1: "péssimo", 2: "ruim", 3: "ok", 4: "bom", 5: "ótimo"}


def report_sections(session: Session, ctx: ReportContext) -> list[Section]:
    if ctx.kind is ReportKind.DAILY:
        return []
    entries = list(
        session.scalars(select(Entry).where(Entry.date >= ctx.start, Entry.date < ctx.end))
    )
    if not entries:
        return []
    moods = [e.mood for e in entries if e.mood]
    energies = [e.energy for e in entries if e.energy]
    items = [Metric("Dias escritos", f"{len(entries)}/{ctx.days}")]
    if moods:
        avg = sum(moods) / len(moods)
        tone = "good" if avg >= 4 else "bad" if avg < 2.5 else "neutral"
        items.append(
            Metric(
                "Humor médio",
                f"{avg:.1f}".replace(".", ","),
                MOODS[round(avg)],
                tone,
                highlight=True,
                score=round((avg - 1) * 25),
            )
        )
    if energies:
        avg = sum(energies) / len(energies)
        items.append(Metric("Energia média", f"{avg:.1f}".replace(".", ",")))
    return [Section("Diário", [Metrics(items)])]
