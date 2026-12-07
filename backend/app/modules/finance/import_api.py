"""Statement import (OFX/CSV), manual accounts/transactions and recurring charges."""

from __future__ import annotations

import base64
import binascii
import datetime as dt
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import OwnerFilter, SessionDep
from app.modules.finance.categorize import Categorizer
from app.modules.finance.importer import (
    ImportError_,
    ParsedFile,
    ParsedRow,
    mark_duplicates,
    parse_file,
    save_rows,
)
from app.modules.finance.models import (
    Account,
    AccountType,
    CategorySource,
    OwnerType,
    Source,
    Transaction,
)
from app.modules.finance.recurring import ai_spending, detect_recurring, set_override
from app.modules.finance.schemas import AccountOut, TransactionOut
from app.modules.finance.transfers import detect_internal_transfers

router = APIRouter(prefix="/api/finance", tags=["finance"])

MAX_FILE_BYTES = 5 * 1024 * 1024


class AccountIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    institution: str = Field(min_length=1, max_length=100)
    type: AccountType = AccountType.CHECKING
    owner_type: OwnerType = OwnerType.PF


@router.post("/accounts", response_model=AccountOut)
def create_account(body: AccountIn, session: SessionDep) -> Account:
    """An account filled by file imports or by hand (e.g. a bank Open Finance does not cover)."""
    account = Account(
        external_id=f"manual-{uuid.uuid4().hex[:12]}",
        institution=body.institution.strip(),
        name=body.name.strip(),
        type=body.type,
        owner_type=body.owner_type,
        source=Source.MANUAL,
        active=True,
        owner_locked=True,
        labels_locked=True,
    )
    session.add(account)
    session.commit()
    return account


class ManualTransactionIn(BaseModel):
    account_id: int
    date: dt.date
    amount_cents: int
    description: str = Field(min_length=1, max_length=255)
    category_id: int | None = None
    notes: str | None = None


@router.post("/transactions", response_model=TransactionOut)
def create_transaction(body: ManualTransactionIn, session: SessionDep) -> Transaction:
    if session.get(Account, body.account_id) is None:
        raise HTTPException(404, "Conta não encontrada")
    tx = Transaction(
        external_id=f"manual-{uuid.uuid4().hex}",
        account_id=body.account_id,
        date=body.date,
        amount_cents=body.amount_cents,
        description=body.description.strip(),
        raw_description=body.description.strip(),
        notes=(body.notes or "").strip() or None,
        source=Source.MANUAL,
    )
    if body.category_id is not None:
        tx.category_id = body.category_id
        tx.category_source = CategorySource.USER
    else:
        match = Categorizer(session).categorize(tx.description, tx.raw_description, None, None)
        tx.category_id, tx.category_source = match.category_id, match.source
    session.add(tx)
    session.commit()
    return tx


@router.delete("/transactions/{tx_id}", status_code=204)
def delete_transaction(tx_id: int, session: SessionDep) -> None:
    """Only hand-entered or imported rows can be deleted (synced ones would come back)."""
    tx = session.get(Transaction, tx_id)
    if tx is None:
        raise HTTPException(404, "Transação não encontrada")
    if tx.source == Source.PLUGGY:
        raise HTTPException(400, "Transações sincronizadas não podem ser apagadas")
    session.delete(tx)
    session.commit()


class ImportIn(BaseModel):
    account_id: int
    filename: str
    content_base64: str
    mapping: dict[str, str | None] | None = None
    invert_signs: bool = False  # card statements often list purchases as positive amounts


class ImportRowOut(BaseModel):
    date: dt.date
    amount_cents: int
    description: str
    external_id: str
    status: str


class ImportPreviewOut(BaseModel):
    format: str
    columns: list[str]
    mapping: dict[str, str | None]
    rows: list[ImportRowOut]
    new: int
    duplicates: int
    possible_duplicates: int


class ImportCommitIn(ImportIn):
    include_possible_duplicates: bool = False


class ImportCommitOut(BaseModel):
    created: int
    skipped: int


def _parse(body: ImportIn, session: SessionDep) -> tuple[Account, ParsedFile]:
    account = session.get(Account, body.account_id)
    if account is None:
        raise HTTPException(404, "Conta não encontrada")
    try:
        content = base64.b64decode(body.content_base64, validate=True)
    except binascii.Error as exc:
        raise HTTPException(422, "Arquivo inválido") from exc
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(413, "Arquivo grande demais (máximo 5 MB)")
    try:
        parsed = parse_file(body.filename, content, body.mapping)
    except ImportError_ as exc:
        raise HTTPException(422, f"Não consegui ler o arquivo: {exc}") from exc
    if body.invert_signs:
        for row in parsed.rows:
            row.amount_cents = -row.amount_cents
            row.external_id += "-inv"
    mark_duplicates(session, account, parsed)
    return account, parsed


def _row(r: ParsedRow) -> ImportRowOut:
    return ImportRowOut(
        date=r.date,
        amount_cents=r.amount_cents,
        description=r.description,
        external_id=r.external_id,
        status=r.status,
    )


@router.post("/import/preview", response_model=ImportPreviewOut)
def import_preview(body: ImportIn, session: SessionDep) -> ImportPreviewOut:
    _, parsed = _parse(body, session)
    count = {s: sum(r.status == s for r in parsed.rows) for s in ("new", "duplicate")}
    return ImportPreviewOut(
        format=parsed.format,
        columns=parsed.columns,
        mapping=parsed.mapping,
        rows=[_row(r) for r in parsed.rows],
        new=count["new"],
        duplicates=count["duplicate"],
        possible_duplicates=sum(r.status == "possible_duplicate" for r in parsed.rows),
    )


@router.post("/import/commit", response_model=ImportCommitOut)
def import_commit(body: ImportCommitIn, session: SessionDep) -> ImportCommitOut:
    account, parsed = _parse(body, session)
    allowed = {"new", "possible_duplicate"} if body.include_possible_duplicates else {"new"}
    rows = [r for r in parsed.rows if r.status in allowed]
    created = save_rows(session, account, rows)
    if created:
        detect_internal_transfers(session, since=min(r.date for r in rows))
    session.commit()
    return ImportCommitOut(created=created, skipped=len(parsed.rows) - created)


class ChargeOut(BaseModel):
    key: str
    name: str
    category: str | None
    cadence: str
    cadence_label: str
    average_cents: int
    monthly_cents: int
    last_date: dt.date
    next_date: dt.date
    occurrences: int
    active: bool
    is_ai: bool
    ignored: bool


class AiMonthOut(BaseModel):
    month: str
    cents: int


class AiToolOut(BaseModel):
    key: str
    name: str
    monthly_cents: int
    last_date: dt.date
    charges: int
    months: list[AiMonthOut]


class RecurringOut(BaseModel):
    charges: list[ChargeOut]
    ai_tools: list[AiToolOut]
    monthly_cents: int
    annual_cents: int
    ai_monthly_cents: int
    ai_annual_cents: int


@router.get("/recurring", response_model=RecurringOut)
def recurring(session: SessionDep, owner: OwnerFilter = OwnerFilter.ALL) -> RecurringOut:
    charges = detect_recurring(session, owner)
    tools = ai_spending(session, owner)
    # AI is counted by its 90-day average (usage billing), the rest by detected cadence.
    ai_monthly = sum(t.monthly_cents for t in tools)
    others = sum(c.monthly_cents for c in charges if c.active and not c.ignored and not c.is_ai)
    monthly = others + ai_monthly
    return RecurringOut(
        charges=[ChargeOut.model_validate(c, from_attributes=True) for c in charges],
        ai_tools=[
            AiToolOut(
                key=t.key,
                name=t.name,
                monthly_cents=t.monthly_cents,
                last_date=t.last_date,
                charges=t.charges,
                months=[AiMonthOut(month=m, cents=c) for m, c in t.months],
            )
            for t in tools
        ],
        monthly_cents=monthly,
        annual_cents=monthly * 12,
        ai_monthly_cents=ai_monthly,
        ai_annual_cents=ai_monthly * 12,
    )


class ChargeUpdate(BaseModel):
    name: str | None = None
    ignored: bool | None = None


@router.patch("/recurring/{key}", status_code=204)
def update_charge(key: str, body: ChargeUpdate, session: SessionDep) -> None:
    set_override(session, key, name=body.name, ignored=body.ignored)
    session.commit()
