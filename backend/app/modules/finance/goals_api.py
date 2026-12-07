"""Budgets, monthly goals, funds, manual assets and net-worth milestones."""

from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app import clock
from app.api.deps import OwnerFilter, SessionDep
from app.modules.finance.dashboard_api import label, parse_month
from app.modules.finance.goals import (
    BudgetLine,
    FundStatus,
    MonthlyGoalStatus,
    NetWorthStatus,
    budget_lines,
    fund_statuses,
    monthly_goal_status,
    net_worth_status,
)
from app.modules.finance.models import (
    Budget,
    Category,
    Fund,
    FundMovement,
    ManualAsset,
    MonthlyGoal,
    NetWorthGoal,
)
from app.modules.finance.schemas import ORMModel

router = APIRouter(prefix="/api/finance", tags=["finance"])

MonthQuery = Query(None, pattern=r"^\d{4}-\d{2}$")


def _month(month: str | None) -> str:
    return label(*parse_month(month))


# -- budgets --------------------------------------------------------------------------------


class BudgetIn(BaseModel):
    category_id: int
    limit_cents: int = Field(ge=0)
    month: str | None = Field(None, pattern=r"^\d{4}-\d{2}$")


@router.get("/budgets", response_model=list[BudgetLine])
def list_budgets(
    session: SessionDep, owner: OwnerFilter = OwnerFilter.ALL, month: str | None = MonthQuery
) -> list[BudgetLine]:
    return budget_lines(session, _month(month), owner)


@router.put("/budgets", response_model=list[BudgetLine])
def set_budget(body: BudgetIn, session: SessionDep) -> list[BudgetLine]:
    """Set a category limit from `month` on (default: this month). 0 removes it from then on."""
    if session.get(Category, body.category_id) is None:
        raise HTTPException(422, "Categoria inexistente")
    month = _month(body.month)
    row = session.scalar(
        select(Budget).where(Budget.category_id == body.category_id, Budget.month == month)
    )
    if row is None:
        session.add(Budget(category_id=body.category_id, month=month, limit_cents=body.limit_cents))
    else:
        row.limit_cents = body.limit_cents
    # A new limit replaces the ones set for later months.
    session.execute(
        delete(Budget).where(Budget.category_id == body.category_id, Budget.month > month)
    )
    session.commit()
    return budget_lines(session, month, OwnerFilter.ALL)


# -- overview --------------------------------------------------------------------------------


class GoalsOverview(BaseModel):
    monthly: MonthlyGoalStatus
    net_worth: NetWorthStatus
    funds: list[FundStatus]


@router.get("/goals", response_model=GoalsOverview)
def goals_overview(
    session: SessionDep, owner: OwnerFilter = OwnerFilter.ALL, month: str | None = MonthQuery
) -> GoalsOverview:
    result = GoalsOverview(
        monthly=monthly_goal_status(session, _month(month), owner),
        net_worth=net_worth_status(session, clock.today()),
        funds=fund_statuses(session),
    )
    session.commit()  # snapshot + achievements
    return result


class MonthlyGoalIn(BaseModel):
    max_spend_cents: int | None = Field(None, ge=0)
    save_target_cents: int | None = Field(None, ge=0)
    month: str | None = Field(None, pattern=r"^\d{4}-\d{2}$")  # None = every month


@router.put("/goals/monthly", response_model=MonthlyGoalStatus)
def set_monthly_goal(body: MonthlyGoalIn, session: SessionDep) -> MonthlyGoalStatus:
    goal = session.scalar(
        select(MonthlyGoal).where(
            MonthlyGoal.month == body.month if body.month else MonthlyGoal.month.is_(None)
        )
    )
    if goal is None:
        goal = MonthlyGoal(month=body.month)
        session.add(goal)
    goal.max_spend_cents = body.max_spend_cents or None
    goal.save_target_cents = body.save_target_cents or None
    session.commit()
    return monthly_goal_status(session, _month(body.month), OwnerFilter.ALL)


# -- net-worth goals --------------------------------------------------------------------------


class NetWorthGoalIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    target_cents: int = Field(gt=0)


class NetWorthGoalOut(ORMModel):
    id: int
    name: str
    target_cents: int
    achieved_at: dt.date | None


@router.get("/goals/net-worth", response_model=list[NetWorthGoalOut])
def list_net_worth_goals(session: SessionDep) -> list[NetWorthGoal]:
    return list(session.scalars(select(NetWorthGoal).order_by(NetWorthGoal.target_cents)))


@router.post("/goals/net-worth", response_model=NetWorthGoalOut)
def create_net_worth_goal(body: NetWorthGoalIn, session: SessionDep) -> NetWorthGoal:
    goal = NetWorthGoal(**body.model_dump())
    session.add(goal)
    session.commit()
    return goal


@router.put("/goals/net-worth/{goal_id}", response_model=NetWorthGoalOut)
def update_net_worth_goal(goal_id: int, body: NetWorthGoalIn, session: SessionDep) -> NetWorthGoal:
    goal = session.get(NetWorthGoal, goal_id)
    if goal is None:
        raise HTTPException(404, "Meta não encontrada")
    if goal.target_cents != body.target_cents:
        goal.achieved_at = None
    goal.name, goal.target_cents = body.name, body.target_cents
    session.commit()
    return goal


@router.delete("/goals/net-worth/{goal_id}", status_code=204)
def delete_net_worth_goal(goal_id: int, session: SessionDep) -> None:
    goal = session.get(NetWorthGoal, goal_id)
    if goal is None:
        raise HTTPException(404, "Meta não encontrada")
    session.delete(goal)
    session.commit()


# -- funds ------------------------------------------------------------------------------------


class FundIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    target_cents: int | None = Field(None, ge=0)
    color: str = Field("#0d9488", pattern=r"^#[0-9a-fA-F]{6}$")
    icon: str | None = Field(None, max_length=20)


class MovementIn(BaseModel):
    amount_cents: int
    date: dt.date | None = None
    note: str | None = Field(None, max_length=200)


class MovementOut(ORMModel):
    id: int
    date: dt.date
    amount_cents: int
    note: str | None


@router.post("/funds", response_model=FundStatus)
def create_fund(body: FundIn, session: SessionDep) -> FundStatus:
    fund = Fund(**body.model_dump())
    session.add(fund)
    session.commit()
    return next(f for f in fund_statuses(session) if f.id == fund.id)


@router.put("/funds/{fund_id}", response_model=FundStatus)
def update_fund(fund_id: int, body: FundIn, session: SessionDep) -> FundStatus:
    fund = session.get(Fund, fund_id)
    if fund is None:
        raise HTTPException(404, "Reserva não encontrada")
    for key, value in body.model_dump().items():
        setattr(fund, key, value)
    session.commit()
    return next(f for f in fund_statuses(session) if f.id == fund.id)


@router.delete("/funds/{fund_id}", status_code=204)
def delete_fund(fund_id: int, session: SessionDep) -> None:
    fund = session.get(Fund, fund_id)
    if fund is None:
        raise HTTPException(404, "Reserva não encontrada")
    session.delete(fund)
    session.commit()


@router.get("/funds/{fund_id}/movements", response_model=list[MovementOut])
def list_movements(fund_id: int, session: SessionDep) -> list[FundMovement]:
    return list(
        session.scalars(
            select(FundMovement)
            .where(FundMovement.fund_id == fund_id)
            .order_by(FundMovement.date.desc(), FundMovement.id.desc())
        )
    )


@router.post("/funds/{fund_id}/movements", response_model=FundStatus)
def add_movement(fund_id: int, body: MovementIn, session: SessionDep) -> FundStatus:
    if session.get(Fund, fund_id) is None:
        raise HTTPException(404, "Reserva não encontrada")
    if body.amount_cents == 0:
        raise HTTPException(422, "O valor não pode ser zero")
    if body.amount_cents < 0:
        balance = next(f.balance_cents for f in fund_statuses(session) if f.id == fund_id)
        if balance + body.amount_cents < 0:
            raise HTTPException(422, "A retirada é maior que o saldo da reserva")
    session.add(
        FundMovement(
            fund_id=fund_id,
            date=body.date or clock.today(),
            amount_cents=body.amount_cents,
            note=(body.note or "").strip() or None,
        )
    )
    session.commit()
    return next(f for f in fund_statuses(session) if f.id == fund_id)


# -- manual assets ----------------------------------------------------------------------------


class AssetIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    value_cents: int


class AssetOut(ORMModel):
    id: int
    name: str
    value_cents: int


@router.get("/assets", response_model=list[AssetOut])
def list_assets(session: SessionDep) -> list[ManualAsset]:
    return list(session.scalars(select(ManualAsset).order_by(ManualAsset.name)))


@router.post("/assets", response_model=AssetOut)
def create_asset(body: AssetIn, session: SessionDep) -> ManualAsset:
    asset = ManualAsset(**body.model_dump())
    session.add(asset)
    session.commit()
    return asset


@router.put("/assets/{asset_id}", response_model=AssetOut)
def update_asset(asset_id: int, body: AssetIn, session: SessionDep) -> ManualAsset:
    asset = session.get(ManualAsset, asset_id)
    if asset is None:
        raise HTTPException(404, "Item não encontrado")
    asset.name, asset.value_cents = body.name, body.value_cents
    session.commit()
    return asset


@router.delete("/assets/{asset_id}", status_code=204)
def delete_asset(asset_id: int, session: SessionDep) -> None:
    asset = session.get(ManualAsset, asset_id)
    if asset is None:
        raise HTTPException(404, "Item não encontrado")
    session.delete(asset)
    session.commit()
