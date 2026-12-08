"""Training sections for the PDF reports."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.modules.training import stats
from app.modules.training.models import Workout
from app.reports.blocks import (
    Column,
    Columns,
    Metric,
    Metrics,
    Note,
    ReportContext,
    ReportKind,
    Section,
    Table,
)


def _in(workouts: list[Workout], start: date, end: date) -> list[Workout]:
    return [w for w in workouts if start <= w.date < end]


def _volume(workouts: list[Workout]) -> int:
    return sum(s.weight_g * s.reps for w in workouts for s in w.sets if not s.warmup)


def _tonnes(grams: int) -> str:
    return f"{grams / 1_000_000:.1f} t".replace(".", ",")


def grouped_records(recs: list[stats.Record]) -> list[tuple[stats.Record, str]]:
    """One line per exercise and workout, e.g. 'Carga máxima e volume'."""
    groups: dict[tuple[int, int], list[stats.Record]] = {}
    for r in recs:
        groups.setdefault((r.exercise_id, r.workout_id), []).append(r)
    out = []
    for items in groups.values():
        labels = [items[0].label] + [i.label.lower() for i in items[1:]]
        text = labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + " e " + labels[-1]
        out.append((items[0], text))
    return out


def report_sections(session: Session, ctx: ReportContext) -> list[Section]:
    last_day = ctx.end.fromordinal(ctx.end.toordinal() - 1)
    workouts = stats.load_workouts(session, until=last_day)
    if not workouts or any(w.demo for w in workouts):
        return []  # fictitious demonstration workouts never go into a report
    period = _in(workouts, ctx.start, ctx.end)
    recs = grouped_records(
        [r for r in stats.records(session, workouts) if ctx.start <= r.date < ctx.end]
    )
    if ctx.kind is ReportKind.DAILY:
        if not period:
            return []
        rows = []
        for w in period:
            names = list(dict.fromkeys(s.exercise.name for s in w.sets))
            rows.append([w.title, ", ".join(names[:4]), _tonnes(_volume([w]))])
        blocks: list[Table | Note] = [Table(["Treino", "Exercícios", "Volume"], rows, "LLR")]
        if recs:
            blocks.append(Note(f"Recordes hoje: {len(recs)}", "good"))
        return [Section("Treino de hoje", list(blocks))]

    streak = stats.streak(workouts, stats.weekly_target(session), last_day)
    expected = max(1, round(streak.target * ctx.days / 7))
    metrics = Metrics(
        [
            Metric(
                "Treinos",
                str(len(period)),
                f"meta {expected}" if ctx.kind is ReportKind.WEEKLY else f"meta ~{expected}",
                highlight=True,
                score=min(100, round(100 * len(period) / expected)),
            ),
            Metric("Volume", _tonnes(_volume(period))),
            Metric("Recordes", str(len(recs)), tone="good" if recs else "neutral"),
            Metric("Sequência", f"{streak.current_weeks} sem.", f"melhor: {streak.best_weeks}"),
        ]
    )
    section_blocks: list[Metrics | Table | Note | Columns] = [metrics]
    if ctx.kind is ReportKind.MONTHLY and workouts:
        weeks = []
        week = stats.week_start(ctx.start)
        while week < ctx.end:
            n = len(_in(workouts, week, week + timedelta(days=7)))
            weeks.append(Column(f"{week:%d/%m}", n, str(n) if n else ""))
            week += timedelta(days=7)
        section_blocks.append(
            Columns(
                weeks,
                reference=streak.target,
                reference_label=f"meta: {streak.target} treinos por semana",
            )
        )
    if len(period) < expected * 0.5:
        section_blocks.append(
            Note(
                f"Só {len(period)} de {expected} treinos previstos no período.",
                tone="warning",
                alert=True,
            )
        )
    if recs:
        section_blocks.append(
            Table(
                ["Data", "Exercício", "Recorde", "Marca"],
                [[f"{r.date:%d/%m}", r.exercise, label, r.detail] for r, label in recs[:10]],
                "LLLR",
            )
        )
    if not period:
        section_blocks.append(Note("Nenhum treino registrado no período."))
    return [Section("Treino", list(section_blocks))]
