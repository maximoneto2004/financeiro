"""Phase 1 API: health, accounts, categories, transactions and a monthly summary."""

from datetime import date

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import Select, func, select, text

from app import __version__, clock
from app.api.deps import OwnerFilter, SessionDep
from app.config import get_settings
from app.demo import has_demo_data
from app.models import Account, Category, CategoryKind, OwnerType, Transaction
from app.schemas import AccountOut, CategoryOut, HealthOut, MonthSummaryOut, TransactionOut

router = APIRouter(prefix="/api")


def _filter_owner[T](stmt: Select[T], owner: OwnerFilter) -> Select[T]:
    if owner is OwnerFilter.ALL:
        return stmt
    return stmt.where(Account.owner_type == owner.value)


@router.get("/health", response_model=HealthOut)
def health(session: SessionDep) -> HealthOut:
    session.execute(text("SELECT 1"))
    settings = get_settings()
    return HealthOut(
        status="ok",
        version=__version__,
        database="ok",
        pluggy_configured=settings.pluggy_configured,
        whatsapp_configured=settings.whatsapp_configured,
        demo_data=has_demo_data(session),
    )


@router.get("/accounts", response_model=list[AccountOut])
def list_accounts(session: SessionDep, owner: OwnerFilter = OwnerFilter.ALL) -> list[Account]:
    stmt = _filter_owner(select(Account), owner).order_by(Account.owner_type, Account.name)
    return list(session.scalars(stmt))


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(session: SessionDep) -> list[Category]:
    return list(session.scalars(select(Category).order_by(Category.kind, Category.name)))


@router.get("/transactions", response_model=list[TransactionOut])
def list_transactions(
    session: SessionDep,
    owner: OwnerFilter = OwnerFilter.ALL,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> list[Transaction]:
    stmt = _filter_owner(select(Transaction).join(Account), owner)
    stmt = stmt.order_by(Transaction.date.desc(), Transaction.id.desc()).limit(limit).offset(offset)
    return list(session.scalars(stmt))


def _parse_month(month: str | None) -> tuple[str, date, date]:
    today = clock.today()
    if month is None:
        year, mon = today.year, today.month
    else:
        try:
            year, mon = (int(p) for p in month.split("-"))
            date(year, mon, 1)
        except ValueError as exc:
            raise HTTPException(422, "month deve estar no formato AAAA-MM") from exc
    start = date(year, mon, 1)
    end = date(year + (mon == 12), mon % 12 + 1, 1)
    return f"{year:04d}-{mon:02d}", start, end


@router.get("/summary/month", response_model=MonthSummaryOut)
def month_summary(
    session: SessionDep,
    owner: OwnerFilter = OwnerFilter.ALL,
    month: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
) -> MonthSummaryOut:
    """Income and spending for a month.

    Internal transfers and transfer-kind categories (e.g. card bill payments) are excluded,
    so card purchases are counted once and money moved between own accounts is not spending.
    """
    label, start, end = _parse_month(month)
    counted = (
        select(Transaction.amount_cents)
        .join(Account)
        .outerjoin(Category, Transaction.category_id == Category.id)
        .where(
            Transaction.date >= start,
            Transaction.date < end,
            Transaction.is_internal_transfer.is_(False),
            (Category.kind.is_(None)) | (Category.kind != CategoryKind.TRANSFER),
        )
    )
    sub = _filter_owner(counted, owner).subquery()
    income, expense, count = session.execute(
        select(
            func.coalesce(func.sum(sub.c.amount_cents).filter(sub.c.amount_cents > 0), 0),
            func.coalesce(func.sum(sub.c.amount_cents).filter(sub.c.amount_cents < 0), 0),
            func.count(),
        )
    ).one()
    return MonthSummaryOut(
        month=label,
        owner=owner.value,
        income_cents=int(income),
        expense_cents=-int(expense),
        transaction_count=int(count),
    )


class AccountUpdate(BaseModel):
    name: str | None = None
    owner_type: OwnerType | None = None
    active: bool | None = None


@router.patch("/accounts/{account_id}", response_model=AccountOut)
def update_account(account_id: int, body: AccountUpdate, session: SessionDep) -> Account:
    account = session.get(Account, account_id)
    if account is None:
        raise HTTPException(404, "Conta não encontrada")
    if body.name is not None:
        account.name = body.name
    if body.owner_type is not None:
        account.owner_type = body.owner_type
        account.owner_locked = True  # syncs stop guessing PF/PJ for this account
    if body.active is not None:
        account.active = body.active
    session.commit()
    return account
