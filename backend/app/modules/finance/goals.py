"""Budgets, monthly goals, funds and gamified net-worth milestones."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import clock
from app.api.deps import OwnerFilter
from app.core_models import AppMeta
from app.modules.finance.insights import base_query, counted_end, month_bounds, totals
from app.modules.finance.models import (
    Account,
    Budget,
    Category,
    Fund,
    FundMovement,
    ManualAsset,
    MonthlyGoal,
    NetWorthGoal,
    NetWorthSnapshot,
    Transaction,
)

DEFAULT_GOALS_KEY = "finance.default_net_worth_goals"
DEFAULT_NET_WORTH_GOALS = (
    ("Primeira meta", 2_000_000),
    ("Segunda meta", 3_000_000),
    ("Terceira meta", 4_000_000),
)
WARNING_SHARE = 80


def ensure_default_net_worth_goals(session: Session) -> int:
    if session.get(AppMeta, DEFAULT_GOALS_KEY) is not None:
        return 0
    for name, target in DEFAULT_NET_WORTH_GOALS:
        session.add(NetWorthGoal(name=name, target_cents=target))
    session.add(AppMeta(key=DEFAULT_GOALS_KEY, value="1"))
    session.flush()
    return len(DEFAULT_NET_WORTH_GOALS)


# -- budgets --------------------------------------------------------------------------------


@dataclass
class BudgetLine:
    category_id: int
    category_name: str
    color: str
    parent_name: str | None
    limit_cents: int
    spent_cents: int
    share: int  # percent of the limit used
    status: str  # ok | warning | over
    inherited_from: str | None  # month the limit was set in, when not this month


def effective_budgets(session: Session, month: str) -> dict[int, tuple[int, str]]:
    """Limit per category for a month: the latest budget set in or before that month."""
    rows = session.execute(
        select(Budget.category_id, Budget.limit_cents, Budget.month)
        .where(Budget.month <= month)
        .order_by(Budget.month)
    ).all()
    out: dict[int, tuple[int, str]] = {}
    for category_id, limit, set_month in rows:
        out[category_id] = (int(limit), set_month)
    return {k: v for k, v in out.items() if v[0] > 0}


def budget_lines(session: Session, month: str, owner: OwnerFilter) -> list[BudgetLine]:
    year, mon = (int(p) for p in month.split("-"))
    start, end = month_bounds(year, mon)
    budgets = effective_budgets(session, month)
    if not budgets:
        return []
    cats = {c.id: c for c in session.scalars(select(Category))}
    spent_by_cat = dict(
        session.execute(
            base_query(select(Transaction.category_id, func.sum(Transaction.amount_cents)), owner)
            .where(Transaction.date >= start, Transaction.date < end, Transaction.amount_cents < 0)
            .group_by(Transaction.category_id)
        ).all()
    )
    lines = []
    for category_id, (limit, set_month) in budgets.items():
        cat = cats.get(category_id)
        if cat is None:
            continue
        ids = {category_id} | {c.id for c in cats.values() if c.parent_id == category_id}
        spent = -sum(int(spent_by_cat.get(i) or 0) for i in ids)
        share = round(spent * 100 / limit) if limit else 0
        status = "over" if spent > limit else "warning" if share >= WARNING_SHARE else "ok"
        parent = cats.get(cat.parent_id) if cat.parent_id else None
        lines.append(
            BudgetLine(
                category_id,
                cat.name,
                cat.color,
                parent.name if parent else None,
                limit,
                spent,
                share,
                status,
                None if set_month == month else set_month,
            )
        )
    return sorted(lines, key=lambda line: line.share, reverse=True)


# -- monthly goal -----------------------------------------------------------------------------


@dataclass
class MonthlyGoalStatus:
    month: str
    max_spend_cents: int | None
    save_target_cents: int | None
    spent_cents: int
    income_cents: int
    saved_cents: int
    spend_share: int | None
    save_share: int | None


def monthly_goal(session: Session, month: str) -> MonthlyGoal | None:
    specific = session.scalar(select(MonthlyGoal).where(MonthlyGoal.month == month))
    return specific or session.scalar(select(MonthlyGoal).where(MonthlyGoal.month.is_(None)))


def monthly_goal_status(session: Session, month: str, owner: OwnerFilter) -> MonthlyGoalStatus:
    year, mon = (int(p) for p in month.split("-"))
    start, end = month_bounds(year, mon)
    income, expense = totals(session, owner, start, counted_end(start, end, clock.today()))
    goal = monthly_goal(session, month)
    max_spend = goal.max_spend_cents if goal else None
    save_target = goal.save_target_cents if goal else None
    saved = income - expense
    return MonthlyGoalStatus(
        month,
        max_spend,
        save_target,
        expense,
        income,
        saved,
        round(expense * 100 / max_spend) if max_spend else None,
        round(saved * 100 / save_target) if save_target else None,
    )


# -- funds ------------------------------------------------------------------------------------


@dataclass
class FundStatus:
    id: int
    name: str
    color: str
    icon: str | None
    target_cents: int | None
    balance_cents: int
    share: int | None


def fund_statuses(session: Session) -> list[FundStatus]:
    balances = dict(
        session.execute(
            select(FundMovement.fund_id, func.sum(FundMovement.amount_cents)).group_by(
                FundMovement.fund_id
            )
        ).all()
    )
    out = []
    for fund in session.scalars(select(Fund).where(Fund.active.is_(True)).order_by(Fund.id)):
        balance = int(balances.get(fund.id) or 0)
        share = round(balance * 100 / fund.target_cents) if fund.target_cents else None
        out.append(
            FundStatus(fund.id, fund.name, fund.color, fund.icon, fund.target_cents, balance, share)
        )
    return out


# -- net worth --------------------------------------------------------------------------------


@dataclass
class NetWorthLevel:
    id: int
    name: str
    target_cents: int
    share: int
    achieved_at: date | None


@dataclass
class NetWorthStatus:
    value_cents: int
    accounts_cents: int
    assets_cents: int
    level: int  # milestones reached
    next_goal: NetWorthLevel | None
    goals: list[NetWorthLevel]
    history: list[tuple[date, int]]


def net_worth(session: Session) -> tuple[int, int]:
    accounts = session.scalar(
        select(func.coalesce(func.sum(Account.balance_cents), 0)).where(Account.active.is_(True))
    )
    assets = session.scalar(select(func.coalesce(func.sum(ManualAsset.value_cents), 0)))
    return int(accounts or 0), int(assets or 0)


def record_snapshot(session: Session, today: date) -> int:
    accounts, assets = net_worth(session)
    value = accounts + assets
    snap = session.scalar(select(NetWorthSnapshot).where(NetWorthSnapshot.date == today))
    if snap is None:
        session.add(NetWorthSnapshot(date=today, value_cents=value))
    else:
        snap.value_cents = value
    for goal in session.scalars(select(NetWorthGoal).where(NetWorthGoal.achieved_at.is_(None))):
        if value >= goal.target_cents:
            goal.achieved_at = today
    session.flush()
    return value


def net_worth_status(session: Session, today: date) -> NetWorthStatus:
    record_snapshot(session, today)
    accounts, assets = net_worth(session)
    value = accounts + assets
    goals = [
        NetWorthLevel(
            g.id,
            g.name,
            g.target_cents,
            max(0, min(100, round(value * 100 / g.target_cents))) if g.target_cents else 0,
            g.achieved_at,
        )
        for g in session.scalars(select(NetWorthGoal).order_by(NetWorthGoal.target_cents))
    ]
    reached = [g for g in goals if g.achieved_at is not None]
    pending = [g for g in goals if g.achieved_at is None]
    history = [
        (s.date, s.value_cents)
        for s in session.scalars(select(NetWorthSnapshot).order_by(NetWorthSnapshot.date))
    ]
    return NetWorthStatus(
        value, accounts, assets, len(reached), pending[0] if pending else None, goals, history
    )
