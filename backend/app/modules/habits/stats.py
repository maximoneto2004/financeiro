"""Streaks and completion rates. A day that is not scheduled never breaks a streak, and today
only counts once it is done (an unfinished today does not break the streak either)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.habits.models import CheckIn, Habit


@dataclass
class HabitStats:
    streak: int
    best_streak: int
    rate_30d: int | None  # percent of scheduled days done in the last 30 days (None: no day)
    done_today: bool
    count_today: int


def counts_by_day(
    session: Session, habit_ids: list[int], start: date, end: date
) -> dict[int, dict[date, int]]:
    """{habit_id: {day: count}} for start <= day <= end."""
    out: dict[int, dict[date, int]] = {h: {} for h in habit_ids}
    if not habit_ids:
        return out
    rows = session.execute(
        select(CheckIn.habit_id, CheckIn.date, CheckIn.count).where(
            CheckIn.habit_id.in_(habit_ids), CheckIn.date >= start, CheckIn.date <= end
        )
    )
    for habit_id, day, count in rows:
        out[habit_id][day] = count
    return out


def habit_stats(habit: Habit, counts: dict[date, int], today: date) -> HabitStats:
    def done(day: date) -> bool:
        return counts.get(day, 0) >= habit.target

    start = habit.created_on
    if counts:
        start = min(start, min(counts))

    # current streak, walking back from today
    streak = 0
    day = today
    while day >= start:
        if habit.scheduled(day):
            if done(day):
                streak += 1
            elif day != today:
                break
        day -= timedelta(days=1)

    best = run = 0
    day = start
    while day <= today:
        if habit.scheduled(day):
            if done(day):
                run += 1
                best = max(best, run)
            elif day != today:
                run = 0
        day += timedelta(days=1)

    scheduled = hits = 0
    for offset in range(30):
        day = today - timedelta(days=offset)
        if day < start or not habit.scheduled(day):
            continue
        if day == today and not done(day):
            continue  # the day is not over yet
        scheduled += 1
        hits += done(day)
    rate = round(100 * hits / scheduled) if scheduled else None
    return HabitStats(
        streak=streak,
        best_streak=best,
        rate_30d=rate,
        done_today=done(today),
        count_today=counts.get(today, 0),
    )


def period_summary(
    habit: Habit, counts: dict[date, int], start: date, end: date
) -> tuple[int, int]:
    """(days done, days scheduled) for start <= day < end, ignoring days before the habit."""
    done = scheduled = 0
    day = max(start, habit.created_on)
    while day < end:
        if habit.scheduled(day):
            scheduled += 1
            done += counts.get(day, 0) >= habit.target
        day += timedelta(days=1)
    return done, scheduled
