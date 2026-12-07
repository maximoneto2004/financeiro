"""Recurring charges (subscriptions) detected from the spending history.

Outflows are grouped by a normalized merchant key. A group is recurring when the gaps between
charges follow a weekly, monthly or yearly cadence and the amounts stay within a tolerance (USD
subscriptions vary with the exchange rate and IOF). AI tools are flagged by category or name.
"""

from __future__ import annotations

import itertools
import re
import statistics
import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.api.deps import OwnerFilter
from app.modules.finance.defaults import DEFAULT_RULES, category_paths
from app.modules.finance.insights import base_query
from app.modules.finance.models import Category, RecurringCharge, Transaction

LOOKBACK_DAYS = 400
AMOUNT_TOLERANCE = 0.30
AI_CATEGORY = "Assinaturas/IA"
AI_PATTERNS = [re.compile(p, re.IGNORECASE) for p, path in DEFAULT_RULES if path == AI_CATEGORY]
NOISE_WORDS = {
    "compra",
    "debito",
    "credito",
    "cartao",
    "pagamento",
    "pag",
    "pgto",
    "assinatura",
    "parcela",
    "com",
    "br",
    "sao",
    "paulo",
    "www",
    "http",
    "https",
}


@dataclass(frozen=True)
class Cadence:
    key: str
    label: str
    min_days: int
    max_days: int
    days: float
    tolerance: float = AMOUNT_TOLERANCE


CADENCES = (
    Cadence("weekly", "Semanal", 5, 9, 7, 0.10),  # weekly groceries are not subscriptions
    Cadence("monthly", "Mensal", 25, 36, 30.44),
    Cadence("yearly", "Anual", 345, 385, 365.25),
)


@dataclass
class Charge:
    key: str
    name: str
    category: str | None
    cadence: str
    cadence_label: str
    average_cents: int
    monthly_cents: int
    last_date: date
    next_date: date
    occurrences: int
    active: bool
    is_ai: bool
    ignored: bool


def merchant_key(description: str) -> str:
    text = unicodedata.normalize("NFKD", description).encode("ascii", "ignore").decode().lower()
    words = [w for w in re.findall(r"[a-z]{2,}", text) if w not in NOISE_WORDS]
    return " ".join(words[:3])


def _pretty(description: str) -> str:
    cleaned = re.sub(r"[*#]+", " ", description)
    cleaned = re.sub(r"\b\d{3,}\b", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:60].title() or description[:60]


def _cadence(gaps: list[int]) -> Cadence | None:
    if not gaps:
        return None
    for cadence in CADENCES:
        hits = sum(cadence.min_days <= g <= cadence.max_days for g in gaps)
        if hits / len(gaps) >= 0.75:
            return cadence
    return None


def detect_recurring(session: Session, owner: OwnerFilter = OwnerFilter.ALL) -> list[Charge]:
    today = clock.today()
    paths = {v: k for k, v in category_paths(session).items()}
    stmt = base_query(
        select(Transaction.date, Transaction.amount_cents, Transaction.description, Category.id),
        owner,
    ).where(Transaction.amount_cents < 0, Transaction.date >= today - timedelta(LOOKBACK_DAYS))
    groups: dict[str, list[tuple[date, int, str, int | None]]] = {}
    for day, cents, desc, category_id in session.execute(stmt.order_by(Transaction.date)):
        key = merchant_key(desc)
        if key:
            groups.setdefault(key, []).append((day, -cents, desc, category_id))

    overrides = {o.key: o for o in session.scalars(select(RecurringCharge))}
    charges: list[Charge] = []
    for key, rows in groups.items():
        if len(rows) < 2:
            continue
        days = [r[0] for r in rows]
        cadence = _cadence([(b - a).days for a, b in itertools.pairwise(days)])
        if cadence is None or (cadence.key == "weekly" and len(rows) < 4):
            continue
        amounts = [r[1] for r in rows]
        typical = statistics.median(amounts)
        if any(abs(a - typical) > typical * cadence.tolerance for a in amounts[-6:]):
            continue
        recent = amounts[-3:]
        average = round(sum(recent) / len(recent))
        last = rows[-1]
        category = paths.get(last[3]) if last[3] is not None else None
        is_ai = (category or "").startswith(AI_CATEGORY) or any(
            p.search(last[2]) for p in AI_PATTERNS
        )
        override = overrides.get(key)
        next_date = last[0] + timedelta(days=round(cadence.days))
        charges.append(
            Charge(
                key=key,
                name=(override.name if override and override.name else _pretty(last[2])),
                category=category,
                cadence=cadence.key,
                cadence_label=cadence.label,
                average_cents=average,
                monthly_cents=round(average * 30.44 / cadence.days),
                last_date=last[0],
                next_date=next_date,
                occurrences=len(rows),
                active=(today - last[0]).days <= cadence.max_days + 10,
                is_ai=is_ai,
                ignored=bool(override and override.ignored),
            )
        )
    charges.sort(key=lambda c: (not c.active, c.ignored, -c.monthly_cents))
    return charges


def set_override(session: Session, key: str, *, name: str | None, ignored: bool | None) -> None:
    override = session.scalar(select(RecurringCharge).where(RecurringCharge.key == key))
    if override is None:
        override = RecurringCharge(key=key, ignored=False)
        session.add(override)
    if name is not None:
        override.name = name.strip() or None
    if ignored is not None:
        override.ignored = ignored
    session.flush()
