"""Expiry status of a document."""

from __future__ import annotations

from datetime import date

from app.modules.documents.models import Document

# Days before the expiry date on which the daily report reminds again.
NUDGE_DAYS = (90, 60, 30, 15, 7, 3, 1, 0)


def days_left(doc: Document, today: date) -> int | None:
    return (doc.expires_on - today).days if doc.expires_on else None


def status(doc: Document, today: date) -> str:
    """expired | expiring | ok | none (no expiry date)."""
    left = days_left(doc, today)
    if left is None:
        return "none"
    if left < 0:
        return "expired"
    if left <= doc.remind_days:
        return "expiring"
    return "ok"


def nudge_today(doc: Document, today: date) -> bool:
    """Whether the daily report should mention it today (not every single day)."""
    left = days_left(doc, today)
    if left is None or doc.archived:
        return False
    if left < 0:
        return -left % 7 == 0  # weekly while expired
    return left == doc.remind_days or (left <= doc.remind_days and left in NUDGE_DAYS)
