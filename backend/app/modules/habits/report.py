"""Habits and tasks in the PDF reports."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.modules.habits import stats
from app.modules.habits.models import Habit, Task
from app.reports.blocks import (
    Bar,
    Bars,
    Block,
    Grid,
    GridRow,
    Metric,
    Metrics,
    Note,
    ReportContext,
    ReportKind,
    Section,
    Table,
)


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


WEEKDAY_SHORT = ("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom")


def _week_grid(habits: list[Habit], counts: dict[int, dict[date, int]], ctx: ReportContext) -> Grid:
    days = [ctx.start + timedelta(days=i) for i in range(ctx.days)]
    rows = []
    for h in habits:
        cells = []
        done = sched = 0
        for day in days:
            n = counts[h.id].get(day, 0)
            if day > ctx.today:
                cells.append("none")
            elif not h.scheduled(day):
                cells.append("off")
            else:
                sched += 1
                if n >= h.target:
                    done += 1
                    cells.append("done")
                else:
                    cells.append("partial" if n else "miss")
        if sched:
            rows.append(GridRow(h.name, cells, f"{done}/{sched}"))
    return Grid([WEEKDAY_SHORT[d.weekday()] for d in days], rows)


def report_sections(session: Session, ctx: ReportContext) -> list[Section]:
    habits = list(
        session.scalars(select(Habit).where(Habit.active.is_(True)).order_by(Habit.position))
    )
    if any(h.demo for h in habits):
        habits = []  # fictitious demo habits never go into a report
    last_day = ctx.end - timedelta(days=1)
    blocks: list[Block] = []
    if habits:
        counts = stats.counts_by_day(
            session, [h.id for h in habits], last_day - timedelta(days=400), last_day
        )
        if ctx.kind is ReportKind.DAILY:
            rows = []
            for h in habits:
                if not h.scheduled(last_day):
                    continue
                s = stats.habit_stats(h, counts[h.id], last_day)
                mark = f"{s.count_today}/{h.target}" if h.target > 1 else "feito"
                rows.append([h.name, mark if s.done_today else "-", f"{s.streak} dia(s)"])
            if rows:
                ok = sum(1 for r in rows if r[1] != "-")
                blocks.append(Note(f"{ok} de {len(rows)} hábitos cumpridos hoje."))
                blocks.append(Table(["Hábito", "Hoje", "Sequência"], rows, "LLR"))
        else:
            bars = []
            total_done = total_sched = 0
            best = (0, "")
            for h in habits:
                done, sched = stats.period_summary(h, counts[h.id], ctx.start, ctx.end)
                if not sched:
                    continue
                total_done += done
                total_sched += sched
                share = round(100 * done / sched)
                tone = "good" if share >= 80 else "bad" if share < 50 else "neutral"
                bars.append(Bar(h.name, share, f"{done}/{sched} dias ({share}%)", tone=tone))
                streak = stats.habit_stats(h, counts[h.id], last_day).streak
                if streak > best[0]:
                    best = (streak, h.name)
            if bars:
                rate = round(100 * total_done / total_sched) if total_sched else 0
                items = [
                    Metric(
                        "Hábitos cumpridos",
                        f"{rate}%",
                        tone="good" if rate >= 80 else "neutral",
                        highlight=True,
                        score=rate,
                    )
                ]
                if best[0]:
                    items.append(Metric("Maior sequência", f"{best[0]} dias", best[1]))
                blocks.append(Metrics(items))
                if ctx.kind is ReportKind.WEEKLY:
                    blocks.append(_week_grid(habits, counts, ctx))
                else:
                    blocks.append(Bars(bars))
                    if rate < 50:
                        blocks.append(
                            Note(f"Hábitos em {rate}% no mês.", tone="warning", alert=True)
                        )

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
    return [Section("Hábitos e tarefas", blocks)]
