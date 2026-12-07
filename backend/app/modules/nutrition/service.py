"""Daily totals and goals for nutrition (also used by reports and the "Hoje" page)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core_models import AppMeta
from app.modules.nutrition import taco
from app.modules.nutrition.models import CustomFood, FoodEntry

GOALS_KEY = "nutrition_goals"


@dataclass
class Goals:
    kcal: int | None = None
    protein_g: int | None = None
    carbs_g: int | None = None
    fat_g: int | None = None


@dataclass
class DayTotals:
    date: date
    kcal: int
    protein_dg: int
    carbs_dg: int
    fat_dg: int
    fiber_dg: int
    entries: int


def get_goals(session: Session) -> Goals:
    meta = session.get(AppMeta, GOALS_KEY)
    if meta is None:
        return Goals()
    data = json.loads(meta.value)
    return Goals(**{k: data.get(k) for k in ("kcal", "protein_g", "carbs_g", "fat_g")})


def set_goals(session: Session, goals: Goals) -> None:
    value = json.dumps(goals.__dict__)
    meta = session.get(AppMeta, GOALS_KEY)
    if meta is None:
        session.add(AppMeta(key=GOALS_KEY, value=value))
    else:
        meta.value = value


def nutrients(food: taco.Food, grams: float) -> dict[str, int]:
    factor = grams / 100
    return {
        "kcal": round(food.kcal * factor),
        "protein_dg": round(food.protein_g * factor * 10),
        "carbs_dg": round(food.carbs_g * factor * 10),
        "fat_dg": round(food.fat_g * factor * 10),
        "fiber_dg": round(food.fiber_g * factor * 10),
    }


def custom_as_food(c: CustomFood) -> taco.Food:
    measures = (("porção", float(c.portion_grams)),) if c.portion_grams else ()
    return taco.Food(
        id=c.id,
        name=c.name,
        category="Meus alimentos",
        kcal=c.kcal,
        protein_g=c.protein_dg / 10,
        carbs_g=c.carbs_dg / 10,
        fat_g=c.fat_dg / 10,
        fiber_g=c.fiber_dg / 10,
        measures=measures,
        custom=True,
    )


def custom_foods(session: Session) -> tuple[taco.Food, ...]:
    return tuple(custom_as_food(c) for c in session.scalars(select(CustomFood)))


def day_totals(session: Session, start: date, end: date) -> list[DayTotals]:
    """Totals for every day in [start, end) that has entries."""
    rows = session.execute(
        select(
            FoodEntry.date,
            func.sum(FoodEntry.kcal),
            func.sum(FoodEntry.protein_dg),
            func.sum(FoodEntry.carbs_dg),
            func.sum(FoodEntry.fat_dg),
            func.sum(FoodEntry.fiber_dg),
            func.count(),
        )
        .where(FoodEntry.date >= start, FoodEntry.date < end)
        .group_by(FoodEntry.date)
        .order_by(FoodEntry.date)
    )
    return [
        DayTotals(d, int(k), int(p), int(c), int(f), int(fi), int(n))
        for d, k, p, c, f, fi, n in rows
    ]


def logged_days(session: Session, end: date, days: int) -> list[DayTotals]:
    return day_totals(session, end - timedelta(days=days - 1), end + timedelta(days=1))
