"""Internal-transfer detection: money moved between the user's own accounts is not spending.

Heuristic: two transactions on different (non credit card) accounts with the same absolute
amount, opposite signs and dates at most MAX_DAYS apart. Matches are marked with
internal_status=auto so the user can confirm or undo them; undone ones are never re-marked.
Transactions the bank itself labels as a transfer between the user's accounts are also marked
auto without a pair (the other side may live in an account that is not synced).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.finance.defaults import (
    CARD_BILL_PAYMENT,
    INTERNAL_TRANSFER,
    UNCATEGORIZED,
    category_paths,
)
from app.modules.finance.models import (
    Account,
    AccountType,
    CategorySource,
    InternalStatus,
    Transaction,
)

MAX_DAYS = 3


@dataclass(frozen=True)
class Candidate:
    id: int
    account_id: int
    date: date
    amount_cents: int


def detect_internal_transfers(session: Session, since: date | None = None) -> int:
    """Pair unreviewed transactions that look like transfers. Returns pairs created."""
    paths = category_paths(session)
    bill_payment = paths.get(CARD_BILL_PAYMENT)
    stmt = (
        select(Transaction.id, Transaction.account_id, Transaction.date, Transaction.amount_cents)
        .join(Account)
        .where(
            Account.type != AccountType.CREDIT_CARD,
            Transaction.transfer_pair_id.is_(None),
            Transaction.internal_status.is_distinct_from(InternalStatus.REJECTED),
            Transaction.internal_status.is_distinct_from(InternalStatus.CONFIRMED),
            Transaction.category_source != CategorySource.USER,
            Transaction.amount_cents != 0,
            # A card bill payment leaves the checking account; it is not money between accounts.
            Transaction.category_id.is_distinct_from(bill_payment),
        )
        .order_by(Transaction.date, Transaction.id)
    )
    if since is not None:
        stmt = stmt.where(Transaction.date >= since)
    rows = [Candidate(*row) for row in session.execute(stmt)]

    outflows: dict[int, list[Candidate]] = {}
    for row in rows:
        if row.amount_cents < 0:
            outflows.setdefault(-row.amount_cents, []).append(row)

    internal_category = paths.get(INTERNAL_TRANSFER)
    used: set[int] = set()
    pairs = 0
    for inflow in (r for r in rows if r.amount_cents > 0):
        best: Candidate | None = None
        for out in outflows.get(inflow.amount_cents, []):
            if out.id in used or out.account_id == inflow.account_id:
                continue
            gap = abs((out.date - inflow.date).days)
            if gap > MAX_DAYS:
                continue
            if best is None or gap < abs((best.date - inflow.date).days):
                best = out
        if best is None:
            continue
        used.update({best.id, inflow.id})
        _mark_pair(session, best.id, inflow.id, internal_category)
        pairs += 1
    session.flush()
    return pairs


def _mark_pair(session: Session, a_id: int, b_id: int, category_id: int | None) -> None:
    a, b = session.get(Transaction, a_id), session.get(Transaction, b_id)
    assert a is not None and b is not None
    for tx, other in ((a, b), (b, a)):
        tx.transfer_pair_id = other.id
        tx.is_internal_transfer = True
        tx.internal_status = InternalStatus.AUTO
        if category_id is not None:
            tx.category_id = category_id


def set_internal(session: Session, tx: Transaction, internal: bool) -> list[Transaction]:
    """Confirm or undo an internal transfer; applies to both sides of a detected pair."""
    affected = [tx]
    if tx.transfer_pair_id:
        other = session.get(Transaction, tx.transfer_pair_id)
        if other is not None:
            affected.append(other)
    paths = category_paths(session)
    internal_category = paths.get(INTERNAL_TRANSFER)
    for item in affected:
        item.is_internal_transfer = internal
        item.internal_status = InternalStatus.CONFIRMED if internal else InternalStatus.REJECTED
        if not internal:
            item.transfer_pair_id = None
            if (
                item.category_id == internal_category
                and item.category_source != CategorySource.USER
            ):
                # Otherwise the transfer-kind category would still keep it out of the totals.
                item.category_id = paths.get(UNCATEGORIZED)
                item.category_source = CategorySource.DEFAULT
    return affected


def unpair(session: Session, tx: Transaction) -> None:
    """Drop an automatic pairing so both sides can be categorized (and paired) again."""
    affected = [tx]
    if tx.transfer_pair_id:
        other = session.get(Transaction, tx.transfer_pair_id)
        if other is not None:
            affected.append(other)
    for item in affected:
        item.transfer_pair_id = None
        item.is_internal_transfer = False
        item.internal_status = None
