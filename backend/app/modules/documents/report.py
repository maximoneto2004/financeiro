"""Expiry reminders in the reports: on reminder days (daily), and the next weeks/months."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.documents.models import Document
from app.modules.documents.status import days_left, nudge_today
from app.reports.blocks import ReportContext, ReportKind, Section, Table


def _when(left: int) -> str:
    if left < 0:
        return f"venceu há {-left} dia(s)"
    if left == 0:
        return "vence hoje"
    return f"em {left} dia(s)"


def report_sections(session: Session, ctx: ReportContext) -> list[Section]:
    docs = list(
        session.scalars(
            select(Document).where(Document.archived.is_(False), Document.expires_on.is_not(None))
        )
    )
    if any(d.demo for d in docs):
        return []
    today = ctx.end - timedelta(days=1)
    if ctx.kind is ReportKind.DAILY:
        chosen = [d for d in docs if nudge_today(d, today)]
    else:
        horizon = 30 if ctx.kind is ReportKind.WEEKLY else 90
        chosen = [
            d
            for d in docs
            if (left := days_left(d, today)) is not None and left <= max(horizon, d.remind_days)
        ]
    if not chosen:
        return []
    chosen.sort(key=lambda d: d.expires_on or today)
    rows = []
    for d in chosen:
        left = days_left(d, today)
        assert d.expires_on is not None and left is not None
        rows.append([d.name, f"{d.expires_on:%d/%m/%Y}", _when(left)])
    return [Section("Vencimentos", [Table(["Documento", "Vence em", "Quando"], rows, "LLR")])]
