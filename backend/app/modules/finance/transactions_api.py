"""Transactions: filtered listing, edits, bulk recategorization and transfer review."""

from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import ColumnElement, Select, func, or_, select

from app.api.deps import OwnerFilter, SessionDep
from app.modules.finance.invoices import refresh_tasks
from app.modules.finance.models import (
    Account,
    Category,
    CategoryKind,
    CategorySource,
    InternalStatus,
    Rule,
    Transaction,
)
from app.modules.finance.rules import matching_transactions, suggest_pattern
from app.modules.finance.schemas import (
    BulkCategory,
    RuleSuggestion,
    TransactionOut,
    TransactionPage,
    TransactionUpdate,
    TransactionUpdateOut,
    TransferPairOut,
)
from app.modules.finance.transfers import detect_internal_transfers, set_internal

router = APIRouter(prefix="/api/finance", tags=["finance"])


def category_with_children(session: SessionDep, category_id: int) -> list[int]:
    children = session.scalars(select(Category.id).where(Category.parent_id == category_id)).all()
    return [category_id, *children]


def counts_as_cash_flow() -> ColumnElement[bool]:
    """Income/spending exclude internal transfers and transfer-kind categories (card bills)."""
    return (Transaction.is_internal_transfer.is_(False)) & (
        Category.kind.is_(None) | (Category.kind != CategoryKind.TRANSFER)
    )


def _filtered(
    session: SessionDep,
    stmt: Select[Transaction],
    *,
    owner: OwnerFilter,
    date_from: date | None,
    date_to: date | None,
    account_id: int | None,
    category_id: int | None,
    uncategorized: bool,
    search: str | None,
    internal: str,
    direction: str | None,
) -> Select[Transaction]:
    if owner is not OwnerFilter.ALL:
        stmt = stmt.where(Account.owner_type == owner.value)
    if date_from:
        stmt = stmt.where(Transaction.date >= date_from)
    if date_to:
        stmt = stmt.where(Transaction.date <= date_to)
    if account_id:
        stmt = stmt.where(Transaction.account_id == account_id)
    if category_id:
        stmt = stmt.where(Transaction.category_id.in_(category_with_children(session, category_id)))
    if uncategorized:
        stmt = stmt.where(or_(Transaction.category_id.is_(None), Category.name == "A categorizar"))
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Transaction.description.ilike(like),
                Transaction.raw_description.ilike(like),
                Transaction.notes.ilike(like),
            )
        )
    if internal == "exclude":
        stmt = stmt.where(Transaction.is_internal_transfer.is_(False))
    elif internal == "only":
        stmt = stmt.where(Transaction.is_internal_transfer.is_(True))
    elif internal == "review":
        stmt = stmt.where(Transaction.internal_status == InternalStatus.AUTO)
    if direction == "in":
        stmt = stmt.where(Transaction.amount_cents > 0)
    elif direction == "out":
        stmt = stmt.where(Transaction.amount_cents < 0)
    return stmt


@router.get("/transactions", response_model=TransactionPage)
def list_transactions(
    session: SessionDep,
    owner: OwnerFilter = OwnerFilter.ALL,
    date_from: date | None = None,
    date_to: date | None = None,
    account_id: int | None = None,
    category_id: int | None = None,
    uncategorized: bool = False,
    search: str | None = Query(None, max_length=100),
    internal: Literal["include", "exclude", "only", "review"] = "include",
    direction: Literal["in", "out"] | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> TransactionPage:
    base = (
        select(Transaction)
        .join(Account)
        .outerjoin(Category, Transaction.category_id == Category.id)
    )
    stmt = _filtered(
        session,
        base,
        owner=owner,
        date_from=date_from,
        date_to=date_to,
        account_id=account_id,
        category_id=category_id,
        uncategorized=uncategorized,
        search=search,
        internal=internal,
        direction=direction,
    )
    sub = stmt.with_only_columns(
        Transaction.amount_cents.label("amount"), counts_as_cash_flow().label("counted")
    ).subquery()
    total, income, expense = session.execute(
        select(
            func.count(),
            func.coalesce(
                func.sum(sub.c.amount).filter(sub.c.amount > 0, sub.c.counted.is_(True)), 0
            ),
            func.coalesce(
                func.sum(sub.c.amount).filter(sub.c.amount < 0, sub.c.counted.is_(True)), 0
            ),
        )
    ).one()
    items = session.scalars(
        stmt.order_by(Transaction.date.desc(), Transaction.id.desc()).limit(limit).offset(offset)
    ).all()
    return TransactionPage(
        items=[TransactionOut.model_validate(t) for t in items],
        total=int(total),
        income_cents=int(income),
        expense_cents=-int(expense),
    )


@router.patch("/transactions/{transaction_id}", response_model=TransactionUpdateOut)
def update_transaction(
    transaction_id: int, body: TransactionUpdate, session: SessionDep
) -> TransactionUpdateOut:
    tx = session.get(Transaction, transaction_id)
    if tx is None:
        raise HTTPException(404, "Transação não encontrada")
    suggestion = None
    fields = body.model_fields_set
    if "category_id" in fields and body.category_id is not None:
        if session.get(Category, body.category_id) is None:
            raise HTTPException(422, "Categoria inexistente")
        changed = tx.category_id != body.category_id
        tx.category_id = body.category_id
        tx.category_source = CategorySource.USER
        if changed:
            pattern = suggest_pattern(tx.description)
            probe = Rule(pattern=pattern, is_regex=False, field="description", category_id=0)
            matches = [
                t
                for t in matching_transactions(session, probe)
                if t.id != tx.id and t.category_id != body.category_id
            ]
            suggestion = RuleSuggestion(
                pattern=pattern, category_id=body.category_id, matches=len(matches)
            )
    if "notes" in fields:
        tx.notes = (body.notes or "").strip() or None
    if "is_internal_transfer" in fields and body.is_internal_transfer is not None:
        set_internal(session, tx, body.is_internal_transfer)
    refresh_tasks(session)
    session.commit()
    session.refresh(tx)
    return TransactionUpdateOut(
        transaction=TransactionOut.model_validate(tx), rule_suggestion=suggestion
    )


@router.post("/transactions/bulk-category")
def bulk_category(body: BulkCategory, session: SessionDep) -> dict[str, int]:
    if session.get(Category, body.category_id) is None:
        raise HTTPException(422, "Categoria inexistente")
    txs = session.scalars(select(Transaction).where(Transaction.id.in_(body.ids))).all()
    for tx in txs:
        tx.category_id = body.category_id
        tx.category_source = CategorySource.USER
    refresh_tasks(session)
    session.commit()
    return {"updated": len(txs)}


@router.get("/transfers/review", response_model=list[TransferPairOut])
def transfers_to_review(session: SessionDep) -> list[TransferPairOut]:
    """Detected internal transfers that the user has not confirmed or undone yet."""
    txs = session.scalars(
        select(Transaction)
        .where(Transaction.internal_status == InternalStatus.AUTO)
        .order_by(Transaction.date.desc())
    ).all()
    by_id = {t.id: t for t in txs}
    pairs: list[TransferPairOut] = []
    seen: set[int] = set()
    for tx in txs:
        if tx.id in seen:
            continue
        other = by_id.get(tx.transfer_pair_id or -1)
        seen.update({tx.id, *([other.id] if other else [])})
        sides = [tx] if other is None else [tx, other]
        out = next((t for t in sides if t.amount_cents < 0), None)
        inc = next((t for t in sides if t.amount_cents > 0), None)
        pairs.append(
            TransferPairOut(
                outflow=TransactionOut.model_validate(out) if out else None,
                inflow=TransactionOut.model_validate(inc) if inc else None,
            )
        )
    return pairs


@router.post("/transfers/detect")
def detect_transfers(session: SessionDep) -> dict[str, int]:
    pairs = detect_internal_transfers(session)
    refresh_tasks(session)
    session.commit()
    return {"pairs": pairs}


@router.post("/transfers/confirm-all")
def confirm_all_transfers(session: SessionDep) -> dict[str, int]:
    txs = session.scalars(
        select(Transaction).where(Transaction.internal_status == InternalStatus.AUTO)
    ).all()
    for tx in txs:
        tx.internal_status = InternalStatus.CONFIRMED
        tx.is_internal_transfer = True
    refresh_tasks(session)
    session.commit()
    return {"confirmed": len(txs)}
