"""Helpers to suggest and apply categorization rules."""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core_models import AppMeta
from app.modules.finance.categorize import Categorizer
from app.modules.finance.models import AccountType, CategorySource, Rule, Transaction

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


BILL_PAYMENT_FIX_KEY = "finance_bill_payment_fix_v1"


def apply_category_fixes(session: Session) -> int:
    """One-time re-run of the category layers after a built-in detection improved.

    v1: card bill payments labelled by the bank as plain transfers ("Pagamento efetuado -
    Pagamento Fatura") were counted as spending on top of the card purchases.
    """
    if session.get(AppMeta, BILL_PAYMENT_FIX_KEY) is not None:
        return 0
    changed = recategorize_all(session)
    session.add(AppMeta(key=BILL_PAYMENT_FIX_KEY, value="1"))
    session.flush()
    return changed
