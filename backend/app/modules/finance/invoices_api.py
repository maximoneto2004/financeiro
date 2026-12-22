"""Invoices API: weekly receipts to invoice, who pays them, and the hand-over to the accountant."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import select

from app.api.deps import SessionDep
from app.modules.finance import invoices
from app.modules.finance.fx import FxUnavailableError
from app.modules.finance.models import InvoiceManualReceipt, InvoicePayer

router = APIRouter(prefix="/api/finance/invoices", tags=["finance"])

Text60 = Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)]
Text100 = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]
Text200 = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=30)]


class ReceiptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    date: date
    payer: str
    payer_key: str
    amount_cents: int  # BRL
    currency: str
    original_amount_cents: int | None
    manual: bool
    note: str | None  # only on receipts added by hand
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


class PayerIn(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    legal_name: Text200 | None = None
    tax_id: Text60 | None = None
    no_tax_id: bool = False
    street: Text200 | None = None
    number: ShortText | None = None
    district: Text100 | None = None
    city: Text100 | None = None
    state: Text100 | None = None
    postal_code: ShortText | None = None
    country: Text100 | None = None
    email: Text200 | None = None
    service: str | None = Field(default=None, max_length=2000)


class PayerOut(PayerIn):
    key: str
    name: str  # as it shows up in the receipts
    missing: list[str]


class InvoicesOut(BaseModel):
    tracking_start: date
    weeks: list[InvoiceWeekOut]
    payers: list[PayerOut]


class WeekIn(BaseModel):
    issued: bool | None = None
    sent: bool | None = None


class ReceiptIn(BaseModel):
    skipped: bool


class ManualReceiptIn(BaseModel):
    date: date
    payer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
    amount_cents: int = Field(gt=0)  # in `currency`
    currency: Literal["BRL", "USD", "EUR", "GBP"] = "BRL"
    note: Text100 | None = None


class StartIn(BaseModel):
    start: date


def _payers(session: SessionDep, weeks: list[invoices.InvoiceWeek]) -> list[PayerOut]:
    """Everyone with a receipt that needs an invoice, with what was filled in about them."""
    names: dict[str, str] = {}
    for week in weeks:
        for receipt in week.billable:
            names.setdefault(invoices.payer_key(receipt.payer), receipt.payer)
    saved = {p.key: p for p in session.scalars(select(InvoicePayer))}
    out = []
    for key, name in sorted(names.items()):
        payer = saved.get(key)
        data = PayerIn.model_validate(payer) if payer else PayerIn()
        out.append(
            PayerOut(
                **data.model_dump(), key=key, name=name, missing=invoices.missing_fields(payer)
            )
        )
    return out


def _overview(session: SessionDep) -> InvoicesOut:
    weeks = invoices.invoice_weeks(session)
    return InvoicesOut(
        tracking_start=invoices.tracking_start(session),
        payers=_payers(session, weeks),
        weeks=[
            InvoiceWeekOut(
                start=week.start,
                end=week.end,
                receipts=[
                    ReceiptOut(
                        id=r.id,
                        date=r.date,
                        payer=r.payer,
                        payer_key=invoices.payer_key(r.payer),
                        amount_cents=r.amount_cents,
                        currency=r.currency,
                        original_amount_cents=r.original_amount_cents,
                        manual=r.manual,
                        note=r.note,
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
            for week in weeks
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


@router.post("/receipts", response_model=InvoicesOut, status_code=201)
def add_receipt(body: ManualReceiptIn, session: SessionDep) -> InvoicesOut:
    try:
        invoices.add_manual_receipt(
            session, body.date, body.payer, body.amount_cents, body.currency, body.note or None
        )
    except FxUnavailableError as exc:
        raise HTTPException(502, f"Não deu para converter: {exc}") from exc
    return _saved(session)


@router.put("/receipts/{receipt_id}", response_model=InvoicesOut)
def update_receipt(receipt_id: str, body: ReceiptIn, session: SessionDep) -> InvoicesOut:
    if not invoices.set_skipped(session, receipt_id, body.skipped):
        raise HTTPException(404, "Recebimento não encontrado")
    return _saved(session)


@router.delete("/receipts/{receipt_id}", response_model=InvoicesOut)
def delete_receipt(receipt_id: str, session: SessionDep) -> InvoicesOut:
    """Only receipts added by hand; the synced ones can be left out instead."""
    number = receipt_id.removeprefix("manual-")
    receipt = session.get(InvoiceManualReceipt, int(number)) if number.isdecimal() else None
    if receipt is None:
        raise HTTPException(404, "Recebimento não encontrado")
    session.delete(receipt)
    return _saved(session)


@router.put("/payers/{key}", response_model=InvoicesOut)
def update_payer(key: str, body: PayerIn, session: SessionDep) -> InvoicesOut:
    key = invoices.payer_key(key)
    payer = session.get(InvoicePayer, key)
    if payer is None:
        payer = InvoicePayer(key=key)
        session.add(payer)
    for name, value in body.model_dump().items():
        setattr(payer, name, value if isinstance(value, bool) else value or None)
    return _saved(session)


@router.put("/start", response_model=InvoicesOut)
def update_start(body: StartIn, session: SessionDep) -> InvoicesOut:
    invoices.set_tracking_start(session, body.start)
    return _saved(session)
