"""Invoices to issue for money received on Wise, grouped by week (Monday to Sunday).

The hub only organizes and reminds: it neither issues the invoice nor sends anything to the
accountant. State is kept per receipt, so one that arrives after the week was sent shows up as
pending again instead of hiding inside a finished week. Each week with receipts becomes a task,
due on the Monday after it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.api.deps import OwnerFilter
from app.config import get_settings
from app.core_models import AppMeta
from app.modules.finance.insights import base_query
from app.modules.finance.models import (
    Account,
    InvoiceReceipt,
    Source,
    Transaction,
    TransactionStatus,
)
from app.modules.tasks.linked import LinkedTask, sync_linked_tasks

START_KEY = "finance.invoices.start"
TASK_PREFIX = "finance:invoices:"
PAGE_ROUTE = "financas/notas"


def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


@dataclass
class Receipt:
    transaction: Transaction
    state: InvoiceReceipt | None

    @property
    def skipped(self) -> bool:
        return self.state is not None and self.state.skipped

    @property
    def issued_at(self) -> datetime | None:
        return self.state.issued_at if self.state else None

    @property
    def sent_at(self) -> datetime | None:
        return self.state.sent_at if self.state else None


@dataclass
class InvoiceWeek:
    start: date
    receipts: list[Receipt] = field(default_factory=list)

    @property
    def end(self) -> date:
        return self.start + timedelta(days=6)

    @property
    def billable(self) -> list[Receipt]:
        return [r for r in self.receipts if not r.skipped]

    @property
    def total_cents(self) -> int:
        return sum(r.transaction.amount_cents for r in self.billable)

    @property
    def issued(self) -> bool:
        return bool(self.billable) and all(r.issued_at for r in self.billable)

    @property
    def sent_at(self) -> datetime | None:
        """When the last receipt was sent; None while any is still waiting."""
        stamps = [r.sent_at for r in self.billable]
        done = [s for s in stamps if s is not None]
        return max(done) if done and len(done) == len(stamps) else None

    @property
    def late_count(self) -> int:
        """Receipts still waiting in a week that already had others sent."""
        waiting = sum(r.sent_at is None for r in self.billable)
        return waiting if waiting < len(self.billable) else 0


def tracking_start(session: Session) -> date:
    """First week under control; older receipts are left out. Starts at the week of first use."""
    row = session.get(AppMeta, START_KEY)
    if row is None:
        row = AppMeta(key=START_KEY, value=monday(clock.today()).isoformat())
        session.add(row)
        session.flush()
    return date.fromisoformat(row.value)


def set_tracking_start(session: Session, day: date) -> None:
    tracking_start(session)
    row = session.get(AppMeta, START_KEY)
    assert row is not None
    row.value = monday(day).isoformat()
    session.flush()


def invoice_weeks(session: Session) -> list[InvoiceWeek]:
    """Weeks with money received on Wise, newest first. Transfers between the user's own
    accounts and conversions are not receipts."""
    stmt = (
        base_query(select(Transaction, InvoiceReceipt), OwnerFilter.ALL)
        .outerjoin(InvoiceReceipt, InvoiceReceipt.transaction_id == Transaction.id)
        .where(
            Account.source == Source.WISE_API,
            Transaction.amount_cents > 0,
            Transaction.status == TransactionStatus.POSTED,
            Transaction.date >= tracking_start(session),
        )
        .order_by(Transaction.date, Transaction.id)
    )
    weeks: dict[date, InvoiceWeek] = {}
    for tx, state in session.execute(stmt):
        start = monday(tx.date)
        weeks.setdefault(start, InvoiceWeek(start)).receipts.append(Receipt(tx, state))
    return sorted(weeks.values(), key=lambda w: w.start, reverse=True)


def _state(session: Session, receipt: Receipt) -> InvoiceReceipt:
    if receipt.state is None:
        receipt.state = InvoiceReceipt(transaction_id=receipt.transaction.id, skipped=False)
        session.add(receipt.state)
    return receipt.state


def mark_week(
    session: Session, start: date, *, issued: bool | None = None, sent: bool | None = None
) -> bool:
    """Tick or untick a week's steps. Sent implies issued. False when the week has no receipts."""
    week = next((w for w in invoice_weeks(session) if w.start == start), None)
    if week is None:
        return False
    now = datetime.now(UTC)
    for receipt in week.billable:
        state = _state(session, receipt)
        if sent:
            state.sent_at = state.sent_at or now
        elif sent is False or issued is False:
            state.sent_at = None
        if issued or sent:
            state.issued_at = state.issued_at or now
        elif issued is False:
            state.issued_at = None
    session.flush()
    return True


def set_skipped(session: Session, transaction_id: int, skipped: bool) -> bool:
    """Money that needs no invoice (e.g. the user's own deposit)."""
    for week in invoice_weeks(session):
        for receipt in week.receipts:
            if receipt.transaction.id == transaction_id:
                _state(session, receipt).skipped = skipped
                session.flush()
                return True
    return False


def refresh_tasks(session: Session) -> None:
    """One to-do per week with receipts, kept in step with the invoices page."""
    if "tasks" not in get_settings().module_keys:
        return
    session.flush()
    wanted = []
    for week in invoice_weeks(session):
        count = len(week.billable)
        if not count:
            continue
        noun = "recebimento" if count == 1 else "recebimentos"
        wanted.append(
            LinkedTask(
                key=f"{TASK_PREFIX}{week.start.isoformat()}",
                title=(f"Enviar notas da Wise ao contador ({week.start:%d/%m} a {week.end:%d/%m})"),
                notes=f"{count} {noun} para emitir nota",
                due_date=week.end + timedelta(days=1),
                link=PAGE_ROUTE,
                done_at=week.sent_at,
            )
        )
    sync_linked_tasks(session, TASK_PREFIX, wanted)


def on_linked_task(session: Session, key: str, done: bool) -> None:
    """The weekly task was ticked (or reopened) on the to-do list."""
    if key.startswith(TASK_PREFIX):
        mark_week(session, date.fromisoformat(key.removeprefix(TASK_PREFIX)), sent=done)
