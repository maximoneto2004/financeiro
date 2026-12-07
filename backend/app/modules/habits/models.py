"""Habits (daily check-ins with streaks) and a simple to-do list."""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import Boolean, Date, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, UTCDateTime

ALL_DAYS = 0b1111111  # bit 0 = Monday … bit 6 = Sunday


def utcnow() -> datetime:
    return datetime.now(UTC)


class Habit(Base):
    __tablename__ = "habits_habits"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    icon: Mapped[str] = mapped_column(String(8), default="✅")
    target: Mapped[int] = mapped_column(Integer, default=1)  # times per scheduled day
    unit: Mapped[str | None] = mapped_column(String(20))  # e.g. "copos", "páginas"
    days_mask: Mapped[int] = mapped_column(Integer, default=ALL_DAYS)
    position: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_on: Mapped[date] = mapped_column(Date)

    def scheduled(self, day: date) -> bool:
        return bool(self.days_mask & (1 << day.weekday()))


class CheckIn(Base):
    __tablename__ = "habits_checkins"
    __table_args__ = (UniqueConstraint("habit_id", "date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    habit_id: Mapped[int] = mapped_column(
        ForeignKey("habits_habits.id", ondelete="CASCADE"), index=True
    )
    date: Mapped[date] = mapped_column(Date, index=True)
    count: Mapped[int] = mapped_column(Integer, default=1)


class Task(Base):
    __tablename__ = "habits_tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    notes: Mapped[str | None] = mapped_column(Text)
    due_date: Mapped[date | None] = mapped_column(Date, index=True)
    priority: Mapped[int] = mapped_column(Integer, default=1)  # 0 low, 1 normal, 2 high
    done_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
