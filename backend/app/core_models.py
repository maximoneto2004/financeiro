"""Hub-wide tables shared by every module."""

from datetime import UTC, date, datetime

from sqlalchemy import Date, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, UTCDateTime


def _utcnow() -> datetime:
    return datetime.now(UTC)


class AppMeta(Base):
    """Small key/value store for app state and settings."""

    __tablename__ = "app_meta"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text)


class ReportRun(Base):
    """A generated report (PDF kept in the reports folder) and whether it went to WhatsApp."""

    __tablename__ = "report_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(10))  # daily | weekly | monthly
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)  # exclusive
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_utcnow)
    trigger: Mapped[str] = mapped_column(String(10))  # manual | schedule
    file_name: Mapped[str | None] = mapped_column(String(200))
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    status: Mapped[str] = mapped_column(String(10))  # saved | sent | error
    error: Mapped[str | None] = mapped_column(Text)
