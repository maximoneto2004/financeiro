"""Invoices API: weekly Wise receipts to invoice and hand over to the accountant."""

from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.api.deps import SessionDep
from app.modules.finance import invoices

router = APIRouter(prefix="/api/finance/invoices", tags=["finance"])


class ReceiptOut(BaseModel):
    transaction_id: int
    date: date
    description: str
    amount_cents: int  # BRL
    currency: str
    original_amount_cents: int | None
    skipped: bool
    sent: bool


class InvoiceWeekOut(BaseModel):
    start: date
    end: date
    receipts: list[ReceiptOut]
    total_cents: int
    issued: bool
    sent_at: datetime | None
    late_count: int


class InvoicesOut(BaseModel):
    tracking_start: date
    weeks: list[InvoiceWeekOut]


class WeekIn(BaseModel):
    issued: bool | None = None
    sent: bool | None = None


class ReceiptIn(BaseModel):
    skipped: bool


class StartIn(BaseModel):
    start: date


def _overview(session: SessionDep) -> InvoicesOut:
    return InvoicesOut(
        tracking_start=invoices.tracking_start(session),
        weeks=[
            InvoiceWeekOut(
                start=week.start,
                end=week.end,
                receipts=[
                    ReceiptOut(
                        transaction_id=r.transaction.id,
                        date=r.transaction.date,
                        description=r.transaction.description,
                        amount_cents=r.transaction.amount_cents,
                        currency=r.transaction.currency,
                        original_amount_cents=r.transaction.original_amount_cents,
                        skipped=r.skipped,
                        sent=r.sent_at is not None,
                    )
                    for r in week.receipts
                ],
                total_cents=week.total_cents,
                issued=week.issued,
                sent_at=week.sent_at,
                late_count=week.late_count,
            )
            for week in invoices.invoice_weeks(session)
        ],
    )


def _saved(session: SessionDep) -> InvoicesOut:
    invoices.refresh_tasks(session)
    session.commit()
    return _overview(session)


@router.get("", response_model=InvoicesOut)
def get_invoices(session: SessionDep) -> InvoicesOut:
    overview = _overview(session)
    session.commit()  # keeps the starting week chosen on first use
    return overview


@router.put("/weeks/{start}", response_model=InvoicesOut)
def update_week(start: date, body: WeekIn, session: SessionDep) -> InvoicesOut:
    if not invoices.mark_week(session, start, issued=body.issued, sent=body.sent):
        raise HTTPException(404, "Nenhum recebimento nessa semana")
    return _saved(session)


@router.put("/receipts/{transaction_id}", response_model=InvoicesOut)
def update_receipt(transaction_id: int, body: ReceiptIn, session: SessionDep) -> InvoicesOut:
    if not invoices.set_skipped(session, transaction_id, body.skipped):
        raise HTTPException(404, "Recebimento não encontrado")
    return _saved(session)


@router.put("/start", response_model=InvoicesOut)
def update_start(body: StartIn, session: SessionDep) -> InvoicesOut:
    invoices.set_tracking_start(session, body.start)
    return _saved(session)
