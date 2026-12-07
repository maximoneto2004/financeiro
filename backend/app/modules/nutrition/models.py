"""Nutrition tables. Nutrients are stored per entry as integers: kcal, and grams x10."""

from __future__ import annotations

import enum
from datetime import UTC, date, datetime

from sqlalchemy import Date, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, UTCDateTime


def utcnow() -> datetime:
    return datetime.now(UTC)


class Meal(enum.StrEnum):
    BREAKFAST = "breakfast"
    LUNCH = "lunch"
    SNACK = "snack"
    DINNER = "dinner"
    OTHER = "other"


MEAL_LABELS = {
    Meal.BREAKFAST: "Café da manhã",
    Meal.LUNCH: "Almoço",
    Meal.SNACK: "Lanche",
    Meal.DINNER: "Jantar",
    Meal.OTHER: "Outros",
}


class FoodEntry(Base):
    __tablename__ = "nutrition_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    meal: Mapped[str] = mapped_column(String(20), default=Meal.OTHER.value)
    taco_id: Mapped[int | None] = mapped_column(Integer)
    custom_food_id: Mapped[int | None] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(200))
    grams: Mapped[int] = mapped_column(Integer)
    kcal: Mapped[int] = mapped_column(Integer, default=0)
    protein_dg: Mapped[int] = mapped_column(Integer, default=0)  # decigrams (g x10)
    carbs_dg: Mapped[int] = mapped_column(Integer, default=0)
    fat_dg: Mapped[int] = mapped_column(Integer, default=0)
    fiber_dg: Mapped[int] = mapped_column(Integer, default=0)
    said: Mapped[str | None] = mapped_column(Text)  # what was said/typed for this item
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class CustomFood(Base):
    """A food the TACO table does not have (a brand product, a recipe), per 100 g."""

    __tablename__ = "nutrition_custom_foods"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    kcal: Mapped[int] = mapped_column(Integer)
    protein_dg: Mapped[int] = mapped_column(Integer, default=0)
    carbs_dg: Mapped[int] = mapped_column(Integer, default=0)
    fat_dg: Mapped[int] = mapped_column(Integer, default=0)
    fiber_dg: Mapped[int] = mapped_column(Integer, default=0)
    portion_grams: Mapped[int | None] = mapped_column(Integer)  # e.g. one bar = 45 g
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
