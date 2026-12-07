"""Report building blocks. Modules describe content with these; the PDF renderer draws them."""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from datetime import date


class ReportKind(enum.StrEnum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"


KIND_LABELS = {
    ReportKind.DAILY: "Relatório do dia",
    ReportKind.WEEKLY: "Relatório da semana",
    ReportKind.MONTHLY: "Relatório do mês",
}


@dataclass(frozen=True)
class ReportContext:
    kind: ReportKind
    start: date  # first day covered
    end: date  # day after the last day covered
    today: date

    @property
    def days(self) -> int:
        return (self.end - self.start).days


@dataclass
class Metric:
    label: str
    value: str
    hint: str | None = None
    tone: str = "neutral"  # neutral | good | bad | accent
    highlight: bool = False  # also shown in the cross-module "Destaques" of the period


@dataclass
class Metrics:
    items: list[Metric]


@dataclass
class Bar:
    label: str
    value: int  # drawn proportionally to the largest value in the block
    text: str  # what to print next to the bar
    marker: int | None = None  # e.g. a budget limit, same unit as value
    tone: str = "neutral"


@dataclass
class Bars:
    items: list[Bar]


@dataclass
class Table:
    columns: list[str]
    rows: list[list[str]]
    align: str = ""  # one letter per column: L or R (default L)


@dataclass
class Note:
    text: str
    tone: str = "neutral"


@dataclass
class Progress:
    label: str
    share: int  # percent, may exceed 100
    text: str


Block = Metrics | Bars | Table | Note | Progress


@dataclass
class Section:
    title: str
    blocks: list[Block] = field(default_factory=list)
    module: str = ""
