"""Tasks in the PDF reports: what is due soon and what got done."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.modules.tasks.models import Task
from app.reports.blocks import Block, Note, ReportContext, ReportKind, Section, Table


def _open_tasks_block(session: Session, ctx: ReportContext) -> Table | None:
    horizon = ctx.end + timedelta(days=0 if ctx.kind is ReportKind.DAILY else 6)
    tasks = list(
        session.scalars(
            select(Task)
            .where(Task.done_at.is_(None), Task.due_date.is_not(None), Task.due_date <= horizon)
            .order_by(Task.due_date, Task.priority.desc())
        )
    )
    if not tasks:
        return None
    rows = []
    for t in tasks[:15]:
        assert t.due_date is not None
        when = "atrasada" if t.due_date < ctx.end else f"{t.due_date:%d/%m}"
        rows.append([when, t.title])
    return Table(["Prazo", "Tarefa"], rows, "LL")


def report_sections(session: Session, ctx: ReportContext) -> list[Section]:
    blocks: list[Block] = []
    if ctx.kind is not ReportKind.DAILY:
        tz = ZoneInfo(get_settings().timezone)
        start = datetime.combine(ctx.start, time(), tz)
        end = datetime.combine(ctx.end, time(), tz)
        n = session.scalar(
            select(func.count(Task.id)).where(Task.done_at >= start, Task.done_at < end)
        )
        if n:
            blocks.append(Note(f"Tarefas concluídas no período: {n}", "good"))
    tasks = _open_tasks_block(session, ctx)
    if tasks:
        blocks.append(Note("Tarefas com prazo chegando:"))
        blocks.append(tasks)
    if not blocks:
        return []
    return [Section("Tarefas", blocks)]
