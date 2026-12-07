"""Google Calendar cache: calendars and events of a rolling window, refreshed periodically."""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import Boolean, Date, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, UTCDateTime


def utcnow() -> datetime:
    return datetime.now(UTC)


class Calendar(Base):
    __tablename__ = "agenda_calendars"

    id: Mapped[int] = mapped_column(primary_key=True)
    google_id: Mapped[str] = mapped_column(String(300), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    color: Mapped[str | None] = mapped_column(String(20))
    primary: Mapped[bool] = mapped_column(Boolean, default=False)
    selected: Mapped[bool] = mapped_column(Boolean, default=True)  # shown and synced


class Event(Base):
    __tablename__ = "agenda_events"
    __table_args__ = (UniqueConstraint("calendar_id", "google_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    calendar_id: Mapped[int] = mapped_column(
        ForeignKey("agenda_calendars.id", ondelete="CASCADE"), index=True
    )
    google_id: Mapped[str] = mapped_column(String(300))
    title: Mapped[str] = mapped_column(String(500), default="(sem título)")
    location: Mapped[str | None] = mapped_column(String(500))
    description: Mapped[str | None] = mapped_column(Text)
    all_day: Mapped[bool] = mapped_column(Boolean, default=False)
    start_at: Mapped[datetime | None] = mapped_column(UTCDateTime())  # timed events
    end_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    start_date: Mapped[date] = mapped_column(Date, index=True)  # local day it starts
    end_date: Mapped[date] = mapped_column(Date)  # local day it ends (inclusive)
    html_link: Mapped[str | None] = mapped_column(String(500))
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
