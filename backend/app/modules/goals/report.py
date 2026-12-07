"""Life goals in the weekly and monthly reports."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.modules.goals.models import Goal, GoalStatus
from app.modules.goals.progress import PACE_LABELS, progress
from app.reports.blocks import Block, Note, Progress, ReportContext, ReportKind, Section


def report_sections(session: Session, ctx: ReportContext) -> list[Section]:
    if ctx.kind is ReportKind.DAILY:
        return []
    goals = list(
        session.scalars(
            select(Goal)
            .options(selectinload(Goal.milestones))
            .where(Goal.status.in_([GoalStatus.ACTIVE, GoalStatus.DONE]))
            .order_by(Goal.position)
        )
    )
    if not goals or any(g.demo for g in goals):
        return []
    last_day = ctx.end - timedelta(days=1)
    blocks: list[Block] = []
    finished = [g for g in goals if g.done_on and ctx.start <= g.done_on < ctx.end]
    for g in finished:
        blocks.append(Note(f"Meta concluída: {g.title}!", "good"))
    for g in goals:
        if g.status != GoalStatus.ACTIVE:
            continue
        p = progress(g, last_day)
        text = f"{round(p.share * 100)}%"
        if PACE_LABELS[p.pace]:
            text += f" · {PACE_LABELS[p.pace]}"
        if p.days_left is not None and p.days_left >= 0:
            text += f" · faltam {p.days_left} dias"
        blocks.append(Progress(f"{g.title} ({g.area})", round(p.share * 100), text))
    if not blocks:
        return []
    return [Section("Metas de vida", blocks)]
