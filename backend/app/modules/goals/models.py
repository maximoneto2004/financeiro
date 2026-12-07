"""Life goals: a target with milestones, a number to reach, or a single thing to do."""

from __future__ import annotations

import enum
from datetime import date

from sqlalchemy import Boolean, Date, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class GoalKind(enum.StrEnum):
    MILESTONES = "milestones"  # progress = milestones done / total
    NUMBER = "number"  # from start_value to target_value (up or down, e.g. weight)
    SINGLE = "single"  # done or not


class GoalStatus(enum.StrEnum):
    ACTIVE = "active"
    DONE = "done"
    PAUSED = "paused"
    DROPPED = "dropped"


class Goal(Base):
    __tablename__ = "goals_goals"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(120))
    area: Mapped[str] = mapped_column(String(40), default="Pessoal")
    why: Mapped[str | None] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(12), default=GoalKind.MILESTONES)
    start_value: Mapped[float | None] = mapped_column(Float)
    target_value: Mapped[float | None] = mapped_column(Float)
    current_value: Mapped[float | None] = mapped_column(Float)
    unit: Mapped[str | None] = mapped_column(String(20))
    target_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(10), default=GoalStatus.ACTIVE)
    done_on: Mapped[date | None] = mapped_column(Date)
    created_on: Mapped[date] = mapped_column(Date)
    position: Mapped[int] = mapped_column(Integer, default=0)
    demo: Mapped[bool] = mapped_column(Boolean, default=False)

    milestones: Mapped[list[Milestone]] = relationship(
        back_populates="goal", cascade="all, delete-orphan", order_by="Milestone.position"
    )
    checkpoints: Mapped[list[Checkpoint]] = relationship(
        back_populates="goal", cascade="all, delete-orphan", order_by="Checkpoint.date"
    )


class Milestone(Base):
    __tablename__ = "goals_milestones"

    id: Mapped[int] = mapped_column(primary_key=True)
    goal_id: Mapped[int] = mapped_column(
        ForeignKey("goals_goals.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(160))
    done_on: Mapped[date | None] = mapped_column(Date)
    position: Mapped[int] = mapped_column(Integer, default=0)

    goal: Mapped[Goal] = relationship(back_populates="milestones")


class Checkpoint(Base):
    """A value recorded for a NUMBER goal, for the progress chart."""

    __tablename__ = "goals_checkpoints"

    id: Mapped[int] = mapped_column(primary_key=True)
    goal_id: Mapped[int] = mapped_column(
        ForeignKey("goals_goals.id", ondelete="CASCADE"), index=True
    )
    date: Mapped[date] = mapped_column(Date)
    value: Mapped[float] = mapped_column(Float)
    note: Mapped[str | None] = mapped_column(String(200))

    goal: Mapped[Goal] = relationship(back_populates="checkpoints")
