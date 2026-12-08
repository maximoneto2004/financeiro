"""Helpers to suggest and apply categorization rules."""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core_models import AppMeta
from app.modules.finance.categorize import Categorizer, is_bill_payment
from app.modules.finance.models import (
    Account,
    AccountType,
    CategorySource,
    InternalStatus,
    Rule,
    Transaction,
)
from app.modules.finance.transfers import detect_internal_transfers, unpair

_NOISE = re.compile(
    r"(\d{2}/\d{2}(/\d{2,4})?|\d+[.,]?\d*|\*+|[-_#:/|]+|\b(pix|ted|doc|compra|pagamento|pag|"
    r"enviado|recebido|transferencia|transferência|debito|débito|credito|crédito|cartao|cartão)\b)",
    re.IGNORECASE,
)


def suggest_pattern(description: str) -> str:
    """A readable text pattern from a description: drop dates, numbers and banking noise."""
    words = _NOISE.sub(" ", description)
    words = re.sub(r"\s+", " ", words).strip()
    if len(words) < 3:
        return description.strip()[:60]
    return " ".join(words.split()[:4])


def matching_transactions(session: Session, rule: Rule) -> list[Transaction]:
    pattern = rule.pattern if rule.is_regex else re.escape(rule.pattern)
    try:
        regex = re.compile(pattern, re.IGNORECASE)
    except re.error:
        return []
    rows = session.scalars(select(Transaction)).all()
    out = []
    for tx in rows:
        text = tx.raw_description if rule.field == "raw_description" else tx.description
        if text and regex.search(text):
            out.append(tx)
    return out


def apply_rule(session: Session, rule: Rule, *, include_user_edits: bool = False) -> int:
    """Set the rule's category on matching transactions. Returns how many changed."""
    changed = 0
    for tx in matching_transactions(session, rule):
        if tx.category_source == CategorySource.USER and not include_user_edits:
            continue
        if tx.category_id != rule.category_id:
            tx.category_id = rule.category_id
            changed += 1
        if tx.category_source != CategorySource.USER:
            tx.category_source = CategorySource.RULE
    session.flush()
    return changed


def recategorize_all(session: Session) -> int:
    """Re-run the category layers on every transaction the user did not edit by hand."""
    categorizer = Categorizer(session)
    changed = 0
    stmt = select(Transaction).where(Transaction.category_source != CategorySource.USER)
    for tx in session.scalars(stmt):
        if tx.is_internal_transfer:
            continue
        match = categorizer.categorize(
            tx.description,
            tx.raw_description,
            tx.provider_category,
            tx.operation_type,
            is_card=tx.account.type == AccountType.CREDIT_CARD,
            amount_cents=tx.amount_cents,
        )
        if (tx.category_id, tx.category_source) != (match.category_id, match.source):
            tx.category_id = match.category_id
            tx.category_source = match.source
            changed += 1
    session.flush()
    return changed


CATEGORY_FIXES = (
    "finance_bill_payment_fix_v1",
    "finance_bill_payment_fix_v2",
    "finance_bill_payment_fix_v3",  # "PAGAMENTO ON LINE" credits on the card
)


def apply_category_fixes(session: Session) -> int:
    """One-time re-run of the category layers after a built-in detection improved.

    v1: card bill payments labelled by the bank as plain transfers ("Pagamento efetuado -
    Pagamento Fatura") were counted as spending on top of the card purchases.
    v2: some of those had been auto-paired as internal transfers with an unrelated inflow of the
    same amount; undo those pairs (never the ones the user confirmed).
    v3: the card side of the payment ("PAGAMENTO ON LINE" credit) counted as a refund/income.
    """
    pending = [key for key in CATEGORY_FIXES if session.get(AppMeta, key) is None]
    if not pending:
        return 0
    unpaired = 0
    stmt = (
        select(Transaction)
        .join(Account)
        .where(
            Transaction.is_internal_transfer.is_(True),
            Transaction.internal_status == InternalStatus.AUTO,
            Account.type != AccountType.CREDIT_CARD,
        )
    )
    for tx in session.scalars(stmt).all():
        if is_bill_payment(f"{tx.description} {tx.raw_description or ''}", is_card=False):
            unpair(session, tx)
            unpaired += 1
    session.flush()
    changed = recategorize_all(session)
    detect_internal_transfers(session)
    for key in pending:
        session.add(AppMeta(key=key, value="1"))
    session.flush()
    return max(changed, unpaired)
