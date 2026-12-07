"""Quick journal: one entry per day with mood, energy, free text and tags."""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import Date, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, UTCDateTime


def utcnow() -> datetime:
    return datetime.now(UTC)


class Entry(Base):
    __tablename__ = "journal_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[date] = mapped_column(Date, unique=True)
    mood: Mapped[int | None] = mapped_column(Integer)  # 1 (awful) … 5 (great)
    energy: Mapped[int | None] = mapped_column(Integer)  # 1 … 5
    text: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[str] = mapped_column(String(300), default="")  # comma-separated, lower case
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)

    @property
    def tag_list(self) -> list[str]:
        return [t for t in self.tags.split(",") if t]
