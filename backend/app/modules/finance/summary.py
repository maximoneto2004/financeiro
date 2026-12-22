"""Finance lines of the WhatsApp message sent with each report: spending vs the period before.

Transactions have a date but no time, and Pluggy refreshes bank data about once a day, so a day
still in progress would nearly always look cheaper than the one before. Only days the bank data
already covers are compared, always against the same number of days; what is known about today is
told apart.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import OwnerFilter
from app.config import get_settings
from app.modules.finance.insights import (
    CategoryTotal,
    expenses_by_category,
    month_bounds,
    shift_month,
    totals,
)
from app.modules.finance.models import Account, PluggyItemState, Source
from app.modules.finance.report import brl
from app.reports.blocks import ReportContext, ReportKind

ALL = OwnerFilter.ALL
ONE_DAY = timedelta(days=1)
# A bank refresh from this hour on counts as covering that whole day.
DAY_CLOSED_HOUR = 20
# A connection further behind than this is reported instead of holding the comparison back.
MAX_LAG_DAYS = 2

MONTHS = (
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
)  # fmt: skip


# -- which days the bank data covers ----------------------------------------------------------


@dataclass
class Coverage:
    through: date  # last day the data covers entirely
    outdated: list[tuple[str, date]] = field(default_factory=list)  # (institution, last day)


def data_coverage(session: Session, today: date) -> Coverage:
    """Without bank connections (manual or imported data), today counts as covered."""
    tz = ZoneInfo(get_settings().timezone)
    rows = session.execute(
        select(Account.institution, PluggyItemState.last_synced_at, PluggyItemState.last_updated_at)
        .join(PluggyItemState, PluggyItemState.item_id == Account.provider_item_id)
        .where(Account.source == Source.PLUGGY, Account.active.is_(True))
        .distinct()
        .order_by(Account.institution)
    )
    through: list[date] = []
    outdated: dict[str, date] = {}
    for institution, synced_at, refreshed_at in rows:
        if synced_at is None:
            continue
        day = min(_covered_day(synced_at, refreshed_at, tz), today)
        if (today - day).days > MAX_LAG_DAYS:
            outdated[institution] = min(day, outdated.get(institution, day))
        else:
            through.append(day)
    fallback = today - ONE_DAY if outdated else today
    return Coverage(min(through, default=fallback), list(outdated.items()))


def _covered_day(synced_at: datetime, refreshed_at: datetime | None, tz: ZoneInfo) -> date:
    if refreshed_at is None:  # Meu Pluggy items may not say when they were refreshed
        return synced_at.astimezone(tz).date() - ONE_DAY
    local = min(synced_at, refreshed_at).astimezone(tz)
    return local.date() if local.hour >= DAY_CLOSED_HOUR else local.date() - ONE_DAY


# -- periods ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Period:
    start: date
    end: date  # exclusive

    @property
    def last(self) -> date:
        return self.end - ONE_DAY


def compared_periods(ctx: ReportContext, through: date) -> tuple[Period, Period]:
    """The covered part of the report period and the equivalent one right before it."""
    if ctx.kind is ReportKind.DAILY:
        day = min(ctx.start, through)
        return Period(day, day + ONE_DAY), Period(day - ONE_DAY, day)
    end = min(ctx.end, through + ONE_DAY)
    if end <= ctx.start:  # nothing covered yet: better the partial period than no message
        end = ctx.end
    current = Period(ctx.start, end)
    if ctx.kind is ReportKind.WEEKLY:
        week = timedelta(days=7)
        return current, Period(current.start - week, current.end - week)
    return current, _month_before(current)


def _month_before(current: Period) -> Period:
    """Whole month against whole month; otherwise the same days of the month before."""
    _, month_end = month_bounds(current.start.year, current.start.month)
    start, end = month_bounds(*shift_month(current.start.year, current.start.month, -1))
    if current.end >= month_end:
        return Period(start, end)
    return Period(start, min(end, start + (current.end - current.start)))


# -- wording ----------------------------------------------------------------------------------


def _day_name(day: date, today: date) -> str:
    names = {0: "hoje", 1: "ontem", 2: "anteontem"}
    return names.get((today - day).days, f"em {day:%d/%m}")


def _versus(current: int, previous: int, reference: str) -> str:
    """'*32% a menos* que ontem (R$ 125,90)', to follow 'você gastou R$ 85,40, '."""
    if current == previous:
        return f"o mesmo que {reference}"
    pct = round(abs(current - previous) * 100 / previous)
    if pct == 0:
        return f"praticamente o mesmo que {reference} ({brl(previous)})"
    if current >= previous * 4:  # "+1.250%" says little: tell how many times it was
        times = f"{current / previous:.1f}".replace(".", ",").removesuffix(",0")
        return f"*{times} vezes* o que gastou {reference} ({brl(previous)})"
    if current < previous:
        pct = min(pct, 99)  # some money was spent
    return f"*{pct}% a {'mais' if current > previous else 'menos'}* que {reference} " + (
        f"({brl(previous)})"
    )


def _headline(when: str, current: int, previous: int, reference: str) -> str:
    """One sentence for the period; also covers either side without spending."""
    when = when[0].upper() + when[1:]
    if current == 0 and previous == 0:
        return f"✅ {when} você não teve gastos, assim como {reference}."
    if current == 0:
        return f"✅ {when} você não teve gastos ({reference}: {brl(previous)})."
    if previous == 0:
        return f"📊 {when} você gastou {brl(current)}. Sem gastos {reference} para comparar."
    icon = "📈" if current > previous else "📉" if current < previous else "📊"
    return f"{icon} {when} você gastou {brl(current)}, {_versus(current, previous, reference)}."


def _category_lines(cats: list[CategoryTotal], current: int, previous: int) -> list[str]:
    lines = []
    top = [c for c in cats if c.amount_cents > 0][:3]
    if top:
        lines.append("Onde mais foi: " + ", ".join(f"{c.name} {brl(c.amount_cents)}" for c in top))
    if not current or not previous or current == previous:
        return lines
    # The category that explains the direction of the change.
    rose = current > previous
    driver = (max if rose else min)(cats, key=lambda c: c.amount_cents - c.previous_cents)
    diff = driver.amount_cents - driver.previous_cents
    word, sign = ("subiu", "+") if rose else ("caiu", "-")
    lines.append(f"O que mais {word}: {driver.name} ({sign}{brl(abs(diff))})")
    return lines


# -- message ----------------------------------------------------------------------------------


def report_message(session: Session, ctx: ReportContext) -> list[str]:
    coverage = data_coverage(session, ctx.today)
    current, before = compared_periods(ctx, coverage.through)
    income, spent = totals(session, ALL, current.start, current.end)
    _, spent_before = totals(session, ALL, before.start, before.end)
    cats = expenses_by_category(
        session, ALL, current.start, current.end, (before.start, before.end)
    )

    when, reference = _labels(ctx, current, before)
    lines = [_headline(when, spent, spent_before, reference)]
    lines += _category_lines(cats, spent, spent_before)
    if ctx.kind is ReportKind.DAILY:
        lines += _daily_extras(session, ctx, current)
    elif ctx.kind is ReportKind.MONTHLY and income:
        left = income - spent
        lines.append(
            f"Entrou {brl(income)} e "
            + (f"sobrou {brl(left)}" if left >= 0 else f"faltou {brl(-left)}")
        )
    for institution, day in coverage.outdated:
        lines.append(
            f"⚠️ {institution} sem dados novos desde {day:%d/%m}: valores podem estar incompletos."
        )
    return lines


def _labels(ctx: ReportContext, current: Period, before: Period) -> tuple[str, str]:
    if ctx.kind is ReportKind.DAILY:
        return _day_name(current.start, ctx.today), _day_name(before.start, ctx.today)
    if ctx.kind is ReportKind.WEEKLY:
        if current.end == ctx.end:
            return "nesta semana", "na semana passada"
        return (
            f"nesta semana, até {current.last:%d/%m},",
            "nos mesmos dias da semana passada",
        )
    month, month_before = MONTHS[current.start.month - 1], MONTHS[before.start.month - 1]
    _, month_end = month_bounds(current.start.year, current.start.month)
    if current.end >= month_end:
        return f"em {month}", f"em {month_before}"
    return f"em {month}, até o dia {current.last.day},", f"no mesmo período de {month_before}"


def _daily_extras(session: Session, ctx: ReportContext, compared: Period) -> list[str]:
    lines = []
    if compared.start < ctx.start:
        _, today = totals(session, ALL, ctx.start, ctx.end)
        lines.append(
            f"Hoje, até agora: {brl(today)} (o banco ainda não mandou o dia completo)"
            if today
            else "Hoje: o banco ainda não mandou os gastos do dia"
        )
    month = Period(compared.start.replace(day=1), compared.end)
    before = _month_before(month)
    _, spent = totals(session, ALL, month.start, month.end)
    _, spent_before = totals(session, ALL, before.start, before.end)
    if spent:
        name, name_before = MONTHS[month.start.month - 1], MONTHS[before.start.month - 1]
        text = f"Em {name}, até o dia {month.last.day}: {brl(spent)}"
        if spent_before:
            text += f", {_versus(spent, spent_before, f'no mesmo período de {name_before}')}"
        lines.append(text)
    return lines
