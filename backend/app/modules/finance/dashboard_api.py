"""Dashboard, month forecast, recurring income and exchange rate."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from app import clock
from app.api.deps import OwnerFilter, SessionDep
from app.modules.finance.analysis import Analysis, analyze, display_name
from app.modules.finance.fx import usd_brl
from app.modules.finance.insights import (
    CategoryTotal,
    Delivery,
    ExpectedIncome,
    Forecast,
    base_query,
    counted_end,
    delivery_summary,
    expected_incomes,
    expenses_by_category,
    forecast,
    month_bounds,
    shift_month,
    top_level_map,
    totals,
)
from app.modules.finance.models import OwnerType, RecurringIncome, Transaction
from app.modules.finance.schemas import ORMModel, TransactionOut

router = APIRouter(prefix="/api/finance", tags=["finance"])


class MonthTotals(BaseModel):
    month: str
    income_cents: int
    expense_cents: int


class OwnerTotals(BaseModel):
    owner: str
    income_cents: int
    expense_cents: int


class FxOut(BaseModel):
    rate: Decimal
    quoted_on: date
    stale: bool


class DashboardOut(BaseModel):
    month: str
    owner: str
    current: MonthTotals
    previous: MonthTotals
    by_category: list[CategoryTotal]
    evolution: list[MonthTotals]
    by_owner: list[OwnerTotals]
    top_expenses: list[TransactionOut]
    delivery: Delivery
    forecast: Forecast
    incomes: list[ExpectedIncome]
    fx: FxOut | None


def parse_month(month: str | None) -> tuple[int, int]:
    if month is None:
        today = clock.today()
        return today.year, today.month
    try:
        year, mon = (int(p) for p in month.split("-"))
        date(year, mon, 1)
    except ValueError as exc:
        raise HTTPException(422, "month deve estar no formato AAAA-MM") from exc
    return year, mon


def label(year: int, month: int) -> str:
    return f"{year:04d}-{month:02d}"


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(
    session: SessionDep,
    owner: OwnerFilter = OwnerFilter.ALL,
    month: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
) -> DashboardOut:
    year, mon = parse_month(month)
    start, end = month_bounds(year, mon)
    py, pm = shift_month(year, mon, -1)
    prev = month_bounds(py, pm)

    counted = counted_end(start, end, clock.today())
    income, expense = totals(session, owner, start, counted)
    p_income, p_expense = totals(session, owner, *prev)

    evolution = []
    for back in range(11, -1, -1):
        y, m = shift_month(year, mon, -back)
        i, e = totals(session, owner, *month_bounds(y, m))
        evolution.append(MonthTotals(month=label(y, m), income_cents=i, expense_cents=e))

    by_owner = []
    for o in (OwnerFilter.PF, OwnerFilter.PJ):
        i, e = totals(session, o, start, counted)
        by_owner.append(OwnerTotals(owner=o.value, income_cents=i, expense_cents=e))

    top = session.scalars(
        base_query(select(Transaction), owner)
        .where(Transaction.date >= start, Transaction.date < end, Transaction.amount_cents < 0)
        .order_by(Transaction.amount_cents)
        .limit(8)
    ).all()

    rate = usd_brl(session) if _has_usd_income(session) else None
    incomes = expected_incomes(session, owner, year, mon, rate)
    session.commit()  # persists the exchange-rate cache

    return DashboardOut(
        month=label(year, mon),
        owner=owner.value,
        current=MonthTotals(month=label(year, mon), income_cents=income, expense_cents=expense),
        previous=MonthTotals(month=label(py, pm), income_cents=p_income, expense_cents=p_expense),
        by_category=expenses_by_category(session, owner, start, end, prev),
        evolution=evolution,
        by_owner=by_owner,
        top_expenses=[TransactionOut.model_validate(t) for t in top],
        delivery=delivery_summary(session, owner, start, end, prev, label(year, mon)),
        forecast=forecast(session, owner, year, mon, clock.today(), incomes),
        incomes=incomes,
        fx=FxOut(rate=rate.value, quoted_on=rate.quoted_on, stale=rate.stale) if rate else None,
    )


@router.get("/analysis", response_model=Analysis)
def analysis(
    session: SessionDep,
    owner: OwnerFilter = OwnerFilter.ALL,
    month: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
) -> Analysis:
    """Every account together (no internal transfers): donuts, flow, calendar, patterns."""
    year, mon = parse_month(month)
    return analyze(session, owner, year, mon, clock.today())


def _has_usd_income(session: SessionDep) -> bool:
    return (
        session.scalar(
            select(RecurringIncome.id).where(
                RecurringIncome.currency == "USD", RecurringIncome.active.is_(True)
            )
        )
        is not None
    )


@router.get("/fx/usd", response_model=FxOut | None)
def fx_usd(session: SessionDep) -> FxOut | None:
    rate = usd_brl(session)
    session.commit()
    return FxOut(rate=rate.value, quoted_on=rate.quoted_on, stale=rate.stale) if rate else None


class RecurringIncomeIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    currency: Literal["BRL", "USD"] = "USD"
    amount_cents: int = Field(gt=0)
    day_of_month: int = Field(ge=1, le=31)
    owner_type: OwnerType = OwnerType.PJ
    match_text: str | None = None
    active: bool = True


class RecurringIncomeOut(ORMModel):
    id: int
    name: str
    currency: str
    amount_cents: int
    day_of_month: int
    owner_type: OwnerType
    match_text: str | None
    active: bool


@router.get("/recurring-incomes", response_model=list[RecurringIncomeOut])
def list_incomes(session: SessionDep) -> list[RecurringIncome]:
    return list(session.scalars(select(RecurringIncome).order_by(RecurringIncome.day_of_month)))


@router.post("/recurring-incomes", response_model=RecurringIncomeOut)
def create_income(body: RecurringIncomeIn, session: SessionDep) -> RecurringIncome:
    data = body.model_dump()
    data["match_text"] = (data["match_text"] or "").strip() or None
    income = RecurringIncome(**data)
    session.add(income)
    session.commit()
    return income


@router.put("/recurring-incomes/{income_id}", response_model=RecurringIncomeOut)
def update_income(income_id: int, body: RecurringIncomeIn, session: SessionDep) -> RecurringIncome:
    income = session.get(RecurringIncome, income_id)
    if income is None:
        raise HTTPException(404, "Renda recorrente não encontrada")
    for key, value in body.model_dump().items():
        setattr(income, key, value)
    income.match_text = (income.match_text or "").strip() or None
    session.commit()
    return income


@router.delete("/recurring-incomes/{income_id}", status_code=204)
def delete_income(income_id: int, session: SessionDep) -> None:
    income = session.get(RecurringIncome, income_id)
    if income is None:
        raise HTTPException(404, "Renda recorrente não encontrada")
    session.delete(income)
    session.commit()


class DaySpend(BaseModel):
    description: str
    amount_cents: int  # positive
    category: str


class DaySummary(BaseModel):
    date: date
    expense_cents: int
    income_cents: int
    count: int
    categories: list[CategoryTotal]
    items: list[DaySpend]


@router.get("/day", response_model=DaySummary)
def day_summary(
    session: SessionDep, owner: OwnerFilter = OwnerFilter.ALL, day: date | None = None
) -> DaySummary:
    """One day's spending by category (for the "Hoje" page), without internal transfers."""
    the_day = day or clock.today()
    end = the_day + timedelta(days=1)
    income, expense = totals(session, owner, the_day, end)
    categories = [
        c
        for c in expenses_by_category(session, owner, the_day, end, (the_day, the_day))
        if c.amount_cents
    ]
    tops = top_level_map(session)
    stmt = (
        base_query(
            select(Transaction.description, Transaction.amount_cents, Transaction.category_id),
            owner,
        )
        .where(Transaction.date == the_day, Transaction.amount_cents < 0)
        .order_by(Transaction.amount_cents)
    )
    rows = list(session.execute(stmt))
    items = [
        DaySpend(
            description=display_name(desc),
            amount_cents=-int(cents),
            category=tops[cat].name if cat in tops else "A categorizar",
        )
        for desc, cents, cat in rows
    ]
    return DaySummary(
        date=the_day,
        expense_cents=expense,
        income_cents=income,
        count=len(rows),
        categories=categories,
        items=items[:8],
    )
