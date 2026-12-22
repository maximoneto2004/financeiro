"""Invoices to issue for money received from clients, grouped by week (Monday to Sunday).

Receipts come from Wise plus the ones the user adds by hand (paid into an account the hub does
not read). The latter live only here, never in `transactions`, so they do not count as income
twice if that account is connected later.

The hub only organizes and reminds: it neither issues the invoice nor sends anything to the
accountant. State is kept per receipt, so one that arrives after the week was sent shows up as
pending again instead of hiding inside a finished week. Each week with receipts becomes a task,
due on the Monday after it.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app import clock
from app.api.deps import OwnerFilter
from app.config import get_settings
from app.core_models import AppMeta
from app.modules.finance.fx import RateBook, convert_cents
from app.modules.finance.insights import base_query
from app.modules.finance.models import (
    Account,
    InvoiceManualReceipt,
    InvoicePayer,
    InvoiceReceipt,
    Source,
    Transaction,
    TransactionStatus,
)
from app.modules.tasks.linked import LinkedTask, sync_linked_tasks

START_KEY = "finance.invoices.start"
TASK_PREFIX = "finance:invoices:"
PAGE_ROUTE = "financas/notas"

_COMPANY_SUFFIXES = {"llc", "inc", "ltd", "ltda", "corp", "co", "sa", "me"}


def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def payer_name(description: str) -> str:
    """Wise descriptions are "<detail> - <who>" (see wise.py) or just "<who>"."""
    return description.split(" - ", 1)[-1].strip()


def payer_key(name: str) -> str:
    """The same client however it is typed: "Example, L.L.C." and "example" match."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    words = re.sub(r"[^a-z0-9 ]", "", plain).split()
    while len(words) > 1 and words[-1] in _COMPANY_SUFFIXES:
        words.pop()
    return " ".join(words) or name.strip().lower()


@dataclass
class Receipt:
    id: str  # "tx-<transaction id>" or "manual-<id>"
    date: date
    payer: str
    amount_cents: int  # BRL
    currency: str
    original_amount_cents: int | None
    state: InvoiceReceipt | InvoiceManualReceipt | None

    @property
    def manual(self) -> bool:
        return isinstance(self.state, InvoiceManualReceipt)

    @property
    def note(self) -> str | None:
        return self.state.note if isinstance(self.state, InvoiceManualReceipt) else None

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
        return sum(r.amount_cents for r in self.billable)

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
    """Weeks with money to invoice, newest first. Transfers between the user's own accounts and
    conversions are not receipts. A receipt added by hand brings in its whole week, even one
    before the starting date, so the message to the accountant is never missing a payment."""
    manual = list(session.scalars(select(InvoiceManualReceipt)))
    manual_weeks = {monday(m.date) for m in manual}
    stmt = (
        base_query(select(Transaction, InvoiceReceipt), OwnerFilter.ALL)
        .outerjoin(InvoiceReceipt, InvoiceReceipt.transaction_id == Transaction.id)
        .where(
            Account.source == Source.WISE_API,
            Transaction.amount_cents > 0,
            Transaction.status == TransactionStatus.POSTED,
            or_(
                Transaction.date >= tracking_start(session),
                *(Transaction.date.between(w, w + timedelta(days=6)) for w in manual_weeks),
            ),
        )
    )
    receipts = [
        Receipt(
            f"tx-{tx.id}",
            tx.date,
            payer_name(tx.description),
            tx.amount_cents,
            tx.currency,
            tx.original_amount_cents,
            state,
        )
        for tx, state in session.execute(stmt)
    ]
    receipts += [
        Receipt(
            f"manual-{m.id}",
            m.date,
            m.payer,
            m.amount_cents,
            m.currency,
            m.original_amount_cents,
            m,
        )
        for m in manual
    ]
    weeks: dict[date, InvoiceWeek] = {}
    for receipt in sorted(receipts, key=lambda r: (r.date, r.id)):
        start = monday(receipt.date)
        weeks.setdefault(start, InvoiceWeek(start)).receipts.append(receipt)
    return sorted(weeks.values(), key=lambda w: w.start, reverse=True)


def _state(session: Session, receipt: Receipt) -> InvoiceReceipt | InvoiceManualReceipt:
    if receipt.state is None:
        transaction_id = int(receipt.id.removeprefix("tx-"))
        receipt.state = InvoiceReceipt(transaction_id=transaction_id, skipped=False)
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


def set_skipped(session: Session, receipt_id: str, skipped: bool) -> bool:
    """Money that needs no invoice (e.g. the user's own deposit)."""
    for week in invoice_weeks(session):
        for receipt in week.receipts:
            if receipt.id == receipt_id:
                _state(session, receipt).skipped = skipped
                session.flush()
                return True
    return False


def add_manual_receipt(
    session: Session, day: date, payer: str, cents: int, currency: str, note: str | None = None
) -> InvoiceManualReceipt:
    """Raises FxUnavailableError when a foreign amount cannot be converted."""
    if currency == "BRL":
        brl, original = cents, None
    else:
        rates = RateBook(session)
        rates.load(currency, day)
        brl, original = convert_cents(cents, rates.rate(currency, day)), cents
    receipt = InvoiceManualReceipt(
        date=day,
        payer=payer,
        note=note,
        currency=currency,
        original_amount_cents=original,
        amount_cents=brl,
        skipped=False,
    )
    session.add(receipt)
    session.flush()
    return receipt


def _in_brazil(payer: InvoicePayer | None) -> bool:
    return payer is not None and payer_key(payer.country or "") in {"brasil", "brazil", "br"}


def missing_fields(payer: InvoicePayer | None) -> list[str]:
    """What the invoice needs about the client and is still blank. The district only counts in
    Brazil: addresses abroad usually have none."""
    required = (
        ("legal_name", "razão social"),
        ("country", "país"),
        ("street", "logradouro"),
        ("number", "número"),
        *((("district", "bairro"),) if _in_brazil(payer) else ()),
        ("city", "cidade"),
        ("state", "estado"),
        ("postal_code", "código postal"),
        ("service", "descrição do serviço"),
    )
    missing = [label for name, label in required if payer is None or not getattr(payer, name)]
    if payer is None or not (payer.tax_id or payer.no_tax_id):
        missing.insert(min(2, len(missing)), "identificação fiscal")
    return missing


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
                title=f"Enviar notas ao contador ({week.start:%d/%m} a {week.end:%d/%m})",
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
