"""Fictitious demo habits (only in a fresh setup; removed when the first real habit is made)."""

from __future__ import annotations

import random
from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import clock
from app.core_models import AppMeta
from app.modules import SeedOptions
from app.modules.habits.models import ALL_DAYS, CheckIn, Habit

SEEDED_KEY = "habits_seeded"

# name, icon, target, unit, days mask, chance of doing it
_DEMO: tuple[tuple[str, str, int, str | None, int, float], ...] = (
    ("Beber água", "💧", 8, "copos", ALL_DAYS, 0.8),
    ("Ler 10 páginas", "📚", 1, None, ALL_DAYS, 0.7),
    ("Alongar", "🧘", 1, None, 0b0011111, 0.6),  # weekdays
    ("Dormir antes da meia-noite", "😴", 1, None, ALL_DAYS, 0.55),
)


def has_demo(session: Session) -> bool:
    return session.scalar(select(Habit.id).where(Habit.demo.is_(True)).limit(1)) is not None


def clear_demo(session: Session) -> None:
    session.execute(delete(Habit).where(Habit.demo.is_(True)))
    session.flush()


def seed_demo(session: Session, today: date | None = None) -> int:
    today = today or clock.today()
    rng = random.Random(42)  # stable demo
    start = today - timedelta(days=60)
    for position, (name, icon, target, unit, mask, chance) in enumerate(_DEMO):
        habit = Habit(
            name=name,
            icon=icon,
            target=target,
            unit=unit,
            days_mask=mask,
            position=position,
            demo=True,
            created_on=start,
        )
        session.add(habit)
        session.flush()
        day = start
        while day < today:
            if habit.scheduled(day) and rng.random() < chance:
                count = target if target == 1 else rng.randint(target - 2, target)
                session.add(CheckIn(habit_id=habit.id, date=day, count=count))
            day += timedelta(days=1)
    session.flush()
    return len(_DEMO)


def seed(session: Session, options: SeedOptions) -> list[str]:
    fresh = session.get(AppMeta, SEEDED_KEY) is None
    if fresh:
        session.add(AppMeta(key=SEEDED_KEY, value="1"))
        session.flush()
    if options.clear_demo:
        clear_demo(session)
        return ["Hábitos: hábitos de demonstração removidos"]
    if options.no_demo or not (fresh or options.demo) or has_demo(session):
        return []
    if session.scalar(select(Habit.id).limit(1)) is not None:
        return []  # real habits exist
    return [f"Hábitos: {seed_demo(session)} hábitos fictícios criados"]
