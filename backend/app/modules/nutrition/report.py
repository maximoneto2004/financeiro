"""Nutrition sections for the PDF reports."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.nutrition import service
from app.modules.nutrition.models import MEAL_LABELS, FoodEntry, Meal
from app.reports.blocks import (
    Metric,
    Metrics,
    Note,
    Progress,
    ReportContext,
    ReportKind,
    Section,
    Table,
)


def _g(dg: int) -> str:
    return f"{dg / 10:.0f} g"


def report_sections(session: Session, ctx: ReportContext) -> list[Section]:
    goals = service.get_goals(session)
    days = service.day_totals(session, ctx.start, ctx.end)
    if not days:
        return []
    if ctx.kind is ReportKind.DAILY:
        day = days[0]
        blocks: list[Metrics | Progress | Table | Note] = []
        targets = (
            ("Calorias", day.kcal, goals.kcal, f"{day.kcal} kcal"),
            ("Proteína", day.protein_dg // 10, goals.protein_g, _g(day.protein_dg)),
            ("Carboidrato", day.carbs_dg // 10, goals.carbs_g, _g(day.carbs_dg)),
            ("Gordura", day.fat_dg // 10, goals.fat_g, _g(day.fat_dg)),
        )
        for label, value, goal, text in targets:
            if goal:
                blocks.append(Progress(label, round(value * 100 / goal), f"{text} de {goal}"))
        if not blocks:
            blocks.append(Metrics([Metric(label, text) for label, _, _, text in targets]))
        entries = session.scalars(
            select(FoodEntry).where(FoodEntry.date == ctx.start).order_by(FoodEntry.id)
        )
        rows = [
            [MEAL_LABELS.get(Meal(e.meal), e.meal), e.name, f"{e.grams} g", f"{e.kcal}"]
            for e in entries
        ]
        blocks.append(Table(["Refeição", "Alimento", "Qtd.", "kcal"], rows, "LLRR"))
        return [Section("Alimentação", list(blocks))]

    n = len(days)
    avg_kcal = round(sum(d.kcal for d in days) / n)
    avg_protein = round(sum(d.protein_dg for d in days) / n)
    metrics = [
        Metric("Dias registrados", f"{n} de {ctx.days}"),
        Metric(
            "Média de calorias",
            f"{avg_kcal} kcal",
            f"meta {goals.kcal}" if goals.kcal else None,
            highlight=True,
        ),
        Metric(
            "Média de proteína",
            _g(avg_protein),
            f"meta {goals.protein_g} g" if goals.protein_g else None,
        ),
    ]
    section: list[Metrics | Note] = [Metrics(metrics)]
    if goals.kcal:
        within = sum(1 for d in days if d.kcal <= goals.kcal * 1.05)
        section.append(Note(f"{within} de {n} dias dentro da meta de calorias."))
    return [Section("Alimentação", list(section))]
