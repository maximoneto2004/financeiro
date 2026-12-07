"""Training sections for the PDF reports."""

from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from app.modules.training import stats
from app.modules.training.models import Workout
from app.reports.blocks import Metric, Metrics, Note, ReportContext, ReportKind, Section, Table


def _in(workouts: list[Workout], start: date, end: date) -> list[Workout]:
    return [w for w in workouts if start <= w.date < end]


def _volume(workouts: list[Workout]) -> int:
    return sum(s.weight_g * s.reps for w in workouts for s in w.sets if not s.warmup)


def _tonnes(grams: int) -> str:
    return f"{grams / 1_000_000:.1f} t".replace(".", ",")


def report_sections(session: Session, ctx: ReportContext) -> list[Section]:
    last_day = ctx.end.fromordinal(ctx.end.toordinal() - 1)
    workouts = stats.load_workouts(session, until=last_day)
    period = _in(workouts, ctx.start, ctx.end)
    recs = [r for r in stats.records(session, workouts) if ctx.start <= r.date < ctx.end]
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
    metrics = Metrics(
        [
            Metric(
                "Treinos",
                str(len(period)),
                f"meta {streak.target}/semana" if ctx.kind is ReportKind.WEEKLY else None,
            ),
            Metric("Volume", _tonnes(_volume(period))),
            Metric("Recordes", str(len(recs)), tone="good" if recs else "neutral"),
            Metric("Sequência", f"{streak.current_weeks} sem.", f"melhor: {streak.best_weeks}"),
        ]
    )
    section_blocks: list[Metrics | Table | Note] = [metrics]
    if recs:
        section_blocks.append(
            Table(
                ["Data", "Exercício", "Recorde", "Marca"],
                [[f"{r.date:%d/%m}", r.exercise, r.label, r.detail] for r in recs[:10]],
                "LLLR",
            )
        )
    if not period:
        section_blocks.append(Note("Nenhum treino registrado no período."))
    return [Section("Treino", list(section_blocks))]
