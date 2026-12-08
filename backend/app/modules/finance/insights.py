"""Dashboard numbers: month comparison, categories, evolution, forecast and recurring income.

Everything here counts cash flow the same way: internal transfers and transfer-kind categories
(card bill payments, investments) are excluded, so card purchases count once.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import ColumnElement, Select, func, select
from sqlalchemy.orm import Session

from app.api.deps import OwnerFilter
from app.modules.finance.defaults import category_paths
from app.modules.finance.fx import Rate, convert_cents
from app.modules.finance.models import (
    Account,
    Budget,
    Category,
    CategoryKind,
    RecurringIncome,
    Transaction,
)

DELIVERY_PATH = "Alimentação/Delivery"
HISTORY_MONTHS = 3
MATCH_DAYS_BEFORE = 5
MATCH_DAYS_AFTER = 7
MATCH_TOLERANCE = Decimal("0.20")


def month_bounds(year: int, month: int) -> tuple[date, date]:
    """First day and the first day of the next month."""
    start = date(year, month, 1)
    end = date(year + (month == 12), month % 12 + 1, 1)
    return start, end


def shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    index = year * 12 + (month - 1) + delta
    return index // 12, index % 12 + 1


def counted() -> ColumnElement[bool]:
    return (Transaction.is_internal_transfer.is_(False)) & (
        Category.kind.is_(None) | (Category.kind != CategoryKind.TRANSFER)
    )


def base_query[*Ts](stmt: Select[*Ts], owner: OwnerFilter) -> Select[*Ts]:
    stmt = (
        stmt.select_from(Transaction)
        .join(Account)
        .outerjoin(Category, Transaction.category_id == Category.id)
    )
    stmt = stmt.where(counted())
    if owner is not OwnerFilter.ALL:
        stmt = stmt.where(Account.owner_type == owner.value)
    return stmt


def counted_end(start: date, end: date, today: date) -> date:
    """End (exclusive) of what already happened: in the current month, entries dated after
    today (card installments, scheduled payments) are left out."""
    return min(end, today + timedelta(days=1)) if start <= today < end else end


def totals(session: Session, owner: OwnerFilter, start: date, end: date) -> tuple[int, int]:
    """(income_cents, expense_cents) with expense as a positive number."""
    amount = Transaction.amount_cents
    stmt = base_query(
        select(
            func.coalesce(func.sum(amount).filter(amount > 0), 0),
            func.coalesce(func.sum(amount).filter(amount < 0), 0),
        ),
        owner,
    ).where(Transaction.date >= start, Transaction.date < end)
    income, expense = session.execute(stmt).one()
    return int(income), -int(expense)


def top_level_map(session: Session) -> dict[int, Category]:
    cats = {c.id: c for c in session.scalars(select(Category))}
    out: dict[int, Category] = {}
    for c in cats.values():
        top = c
        while top.parent_id and top.parent_id in cats:
            top = cats[top.parent_id]
        out[c.id] = top
    return out


@dataclass
class CategoryTotal:
    category_id: int
    name: str
    color: str
    amount_cents: int = 0
    previous_cents: int = 0


def expenses_by_category(
    session: Session, owner: OwnerFilter, start: date, end: date, prev: tuple[date, date]
) -> list[CategoryTotal]:
    tops = top_level_map(session)
    result: dict[int, CategoryTotal] = {}
    for (s, e), attr in (((start, end), "amount_cents"), (prev, "previous_cents")):
        stmt = (
            base_query(select(Transaction.category_id, func.sum(Transaction.amount_cents)), owner)
            .where(Transaction.date >= s, Transaction.date < e, Transaction.amount_cents < 0)
            .group_by(Transaction.category_id)
        )
        for category_id, cents in session.execute(stmt):
            top = tops.get(category_id) if category_id else None
            key = top.id if top else 0
            entry = result.setdefault(
                key,
                CategoryTotal(
                    key, top.name if top else "A categorizar", top.color if top else "#a1a1aa"
                ),
            )
            setattr(entry, attr, getattr(entry, attr) - int(cents))
    return sorted(result.values(), key=lambda c: c.amount_cents, reverse=True)


def delivery_category_ids(session: Session) -> list[int]:
    delivery = category_paths(session).get(DELIVERY_PATH)
    if delivery is None:
        return []
    children = session.scalars(select(Category.id).where(Category.parent_id == delivery)).all()
    return [delivery, *children]


@dataclass
class Delivery:
    spent_cents: int
    orders: int
    previous_cents: int
    limit_cents: int | None
    category_id: int | None


def delivery_summary(
    session: Session,
    owner: OwnerFilter,
    start: date,
    end: date,
    prev: tuple[date, date],
    label: str,
) -> Delivery:
    ids = delivery_category_ids(session)

    def spent(s: date, e: date) -> tuple[int, int]:
        if not ids:
            return 0, 0
        stmt = base_query(
            select(func.coalesce(func.sum(Transaction.amount_cents), 0), func.count()), owner
        ).where(
            Transaction.date >= s,
            Transaction.date < e,
            Transaction.amount_cents < 0,
            Transaction.category_id.in_(ids),
        )
        cents, count = session.execute(stmt).one()
        return -int(cents), int(count)

    current, orders = spent(start, end)
    previous, _ = spent(*prev)
    limit = None
    if ids:
        limit = session.scalar(
            select(Budget.limit_cents).where(Budget.category_id == ids[0], Budget.month == label)
        )
    return Delivery(current, orders, previous, limit, ids[0] if ids else None)


@dataclass
class ReceivedIncome:
    transaction_id: int
    date: date
    amount_cents: int
    effective_rate: Decimal | None


@dataclass
class ExpectedIncome:
    id: int
    name: str
    currency: str
    amount_cents: int
    day_of_month: int
    owner_type: str
    expected_date: date
    expected_brl_cents: int | None
    received: ReceivedIncome | None = None


def expected_incomes(
    session: Session, owner: OwnerFilter, year: int, month: int, rate: Rate | None
) -> list[ExpectedIncome]:
    stmt = select(RecurringIncome).where(RecurringIncome.active.is_(True))
    if owner is not OwnerFilter.ALL:
        stmt = stmt.where(RecurringIncome.owner_type == owner.value)
    days = calendar.monthrange(year, month)[1]
    out: list[ExpectedIncome] = []
    used: set[int] = set()
    for inc in session.scalars(stmt.order_by(RecurringIncome.day_of_month)):
        expected_date = date(year, month, min(inc.day_of_month, days))
        if inc.currency == "USD":
            expected = convert_cents(inc.amount_cents, rate.value) if rate else None
        else:
            expected = inc.amount_cents
        item = ExpectedIncome(
            inc.id,
            inc.name,
            inc.currency,
            inc.amount_cents,
            inc.day_of_month,
            inc.owner_type.value,
            expected_date,
            expected,
        )
        item.received = _match_received(session, inc, expected_date, expected, used)
        if item.received:
            used.add(item.received.transaction_id)
        out.append(item)
    return out


def _match_received(
    session: Session,
    inc: RecurringIncome,
    expected_date: date,
    expected_cents: int | None,
    used: set[int],
) -> ReceivedIncome | None:
    stmt = (
        select(Transaction)
        .join(Account)
        .where(
            Account.owner_type == inc.owner_type,
            Transaction.amount_cents > 0,
            Transaction.is_internal_transfer.is_(False),
            Transaction.date >= expected_date - timedelta(days=MATCH_DAYS_BEFORE),
            Transaction.date <= expected_date + timedelta(days=MATCH_DAYS_AFTER),
        )
    )
    if inc.match_text:
        stmt = stmt.where(Transaction.description.ilike(f"%{inc.match_text}%"))
    best: Transaction | None = None
    best_gap: Decimal | None = None
    for tx in session.scalars(stmt):
        if tx.id in used:
            continue
        if expected_cents:
            gap = abs(Decimal(tx.amount_cents - expected_cents)) / Decimal(expected_cents)
            if gap > MATCH_TOLERANCE:
                continue
        else:
            gap = Decimal(0) if inc.match_text else Decimal(1)
            if not inc.match_text:
                continue
        if best_gap is None or gap < best_gap:
            best, best_gap = tx, gap
    if best is None:
        return None
    effective = None
    if inc.currency == "USD" and inc.amount_cents:
        effective = (Decimal(best.amount_cents) / Decimal(inc.amount_cents)).quantize(
            Decimal("0.0001")
        )
    return ReceivedIncome(best.id, best.date, best.amount_cents, effective)


@dataclass
class ForecastPoint:
    date: date
    actual_cents: int | None
    projected_cents: int | None


@dataclass
class Forecast:
    is_current_month: bool
    days_elapsed: int
    days_in_month: int
    income_so_far_cents: int
    expense_so_far_cents: int
    projected_income_cents: int
    projected_expense_cents: int
    pending_income_cents: int
    daily_expense_rate_cents: int
    projected_balance_cents: int
    points: list[ForecastPoint] = field(default_factory=list)


def history_daily_rate(session: Session, owner: OwnerFilter, year: int, month: int) -> int | None:
    spent_total = 0
    days_total = 0
    for back in range(1, HISTORY_MONTHS + 1):
        y, m = shift_month(year, month, -back)
        start, end = month_bounds(y, m)
        _, expense = totals(session, owner, start, end)
        if expense:
            spent_total += expense
            days_total += (end - start).days
    return spent_total // days_total if days_total else None


def forecast(
    session: Session,
    owner: OwnerFilter,
    year: int,
    month: int,
    today: date,
    incomes: list[ExpectedIncome],
) -> Forecast:
    start, end = month_bounds(year, month)
    days = (end - start).days
    is_current = start <= today < end
    elapsed = (today - start).days + 1 if is_current else days

    amount = Transaction.amount_cents
    daily_rows = session.execute(
        base_query(
            select(
                Transaction.date,
                func.coalesce(func.sum(amount).filter(amount > 0), 0),
                func.coalesce(func.sum(amount).filter(amount < 0), 0),
            ),
            owner,
        )
        .where(Transaction.date >= start, Transaction.date < end)
        .group_by(Transaction.date)
    ).all()
    by_day = {d: (int(i), -int(e)) for d, i, e in daily_rows}
    income_so_far = sum(i for d, (i, _) in by_day.items() if (d - start).days < elapsed)
    expense_so_far = sum(e for d, (_, e) in by_day.items() if (d - start).days < elapsed)

    pending = [
        inc for inc in incomes if is_current and inc.received is None and inc.expected_brl_cents
    ]
    pending_total = sum(inc.expected_brl_cents or 0 for inc in pending)

    if is_current:
        pace = expense_so_far // elapsed if elapsed else 0
        history = history_daily_rate(session, owner, year, month)
        weight = Decimal(elapsed) / Decimal(days)
        rate = pace if history is None else int(weight * pace + (1 - weight) * history)
    else:
        rate = 0
    remaining = days - elapsed
    projected_expense = expense_so_far + rate * remaining
    projected_income = income_so_far + pending_total

    points: list[ForecastPoint] = []
    running = 0
    pending_by_day: dict[date, int] = {}
    for inc in pending:
        when = max(inc.expected_date, today + timedelta(days=1))
        pending_by_day[when] = pending_by_day.get(when, 0) + (inc.expected_brl_cents or 0)
    projected = None
    for offset in range(days):
        day = start + timedelta(days=offset)
        if offset < elapsed:
            income, expense = by_day.get(day, (0, 0))
            running += income - expense
            actual: int | None = running
            projected = running if offset == elapsed - 1 else None
        else:
            actual = None
            base = projected if projected is not None else running
            projected = base - rate + pending_by_day.get(day, 0)
        points.append(ForecastPoint(day, actual, projected))

    return Forecast(
        is_current_month=is_current,
        days_elapsed=elapsed,
        days_in_month=days,
        income_so_far_cents=income_so_far,
        expense_so_far_cents=expense_so_far,
        projected_income_cents=projected_income,
        projected_expense_cents=projected_expense,
        pending_income_cents=pending_total,
        daily_expense_rate_cents=rate,
        projected_balance_cents=projected_income - projected_expense,
        points=points,
    )
