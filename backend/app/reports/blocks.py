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
    # 0-100: how well this area went in the period; the report score averages these.
    score: int | None = None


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
    tone: str = "neutral"  # neutral | good | bad | warning
    alert: bool = False  # also a candidate for the "Atenção" list at the top


@dataclass
class Column:
    label: str
    value: int
    text: str = ""  # printed above the column ("" = nothing)
    tone: str = "neutral"


@dataclass
class Columns:
    """Vertical bars (days of the week, months). `reference` draws a dashed line (an average)."""

    items: list[Column]
    reference: int | None = None
    reference_label: str = ""


@dataclass
class Slice:
    label: str
    value: int
    text: str
    color: str  # hex


@dataclass
class Donut:
    slices: list[Slice]
    center: str
    center_hint: str = ""


@dataclass
class GridRow:
    label: str
    cells: list[str]  # "done" | "partial" | "miss" | "off" (not scheduled) | "none"
    text: str = ""


@dataclass
class Grid:
    columns: list[str]
    rows: list[GridRow]


@dataclass
class Score:
    value: int  # 0-100
    previous: int | None
    summary: str
    parts: list[tuple[str, int]] = field(default_factory=list)  # (area, score)


@dataclass
class Progress:
    label: str
    share: int  # percent, may exceed 100
    text: str


Block = Metrics | Bars | Table | Note | Progress | Columns | Donut | Grid | Score


@dataclass
class Section:
    title: str
    blocks: list[Block] = field(default_factory=list)
    module: str = ""
