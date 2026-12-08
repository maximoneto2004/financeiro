"""Deeper month analysis for the dashboard tabs: every account together, without the money
moved between the user's own accounts (internal transfers and card bill payments are left out
by `insights.base_query`).

Gives the pieces for donuts (income sources, expenses by category with sub-categories), a flow
chart (income -> categories -> left over), a spending calendar, spending by weekday, top
merchants, category trends and plain-language insights.
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import OwnerFilter
from app.modules.finance.insights import base_query, month_bounds, shift_month
from app.modules.finance.models import Account, AccountType, Category, CategoryKind, Transaction
from app.modules.finance.recurring import _pretty, merchant_key
from app.modules.finance.report import ACCOUNT_KIND, PIX_TEXT, looks_like_person

UNCATEGORIZED_COLOR = "#a1a1aa"
OTHERS_COLOR = "#cbd5e1"
WEEKDAY_NAMES = ("Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo")

# Where income comes from, decided by the description when the category does not say it.
# Colors follow the validated categorical order (blue, orange, aqua, yellow, magenta, green).
SOURCE_COLORS = {
    "Clientes e trabalho": "#257de0",
    "Exterior / câmbio": "#f47230",
    "Pix recebidos": "#00b894",
    "Transferências recebidas": "#f2a600",
    "Rendimentos": "#ee7fac",
    "Estornos e reembolsos": "#008a17",
    "Outras entradas": "#94a3b8",
}
_SOURCE_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(rendimento|rendimentos|juros|remunera|cdb|tesouro)\b"), "Rendimentos"),
    (re.compile(r"\b(estorno|reembolso|cashback|devolu\w*|chargeback)\b"), "Estornos e reembolsos"),
    (
        re.compile(r"\b(cambio|cambial|remessa|wise|payoneer|deel|remote|husky|swift)\b"),
        "Exterior / câmbio",
    ),
    (re.compile(r"\bpix\b"), "Pix recebidos"),
    (re.compile(r"\b(ted|doc|transf\w*|transferencia)\b"), "Transferências recebidas"),
    (
        re.compile(r"\b(salario|pagamento|honorario\w*|nota fiscal|nf|servico\w*)\b"),
        "Clientes e trabalho",
    ),
)


def _plain(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def income_source(description: str, category: str | None) -> str:
    if category in ("Clientes PJ", "Pró-labore"):
        return "Clientes e trabalho"
    if category == "Rendimentos":
        return "Rendimentos"
    text = _plain(description)
    for pattern, label in _SOURCE_RULES:
        if pattern.search(text):
            return label
    return "Outras entradas"


def payer_name(description: str) -> str:
    """Who sent the money: the person/company of a Pix, else a cleaned description."""
    found = PIX_TEXT.match(description)
    if found:
        name = found.group("name").strip(" -:")
        if name:
            return name.title() if looks_like_person(name) else name[:40]
    return _pretty(description)


@dataclass
class Slice:
    key: str
    label: str
    color: str
    cents: int = 0
    count: int = 0
    previous_cents: int = 0
    children: list[Slice] = field(default_factory=list)


@dataclass
class DayTotal:
    day: date
    expense_cents: int = 0
    income_cents: int = 0
    count: int = 0


@dataclass
class WeekdayTotal:
    weekday: int
    label: str
    average_cents: int
    share: float  # of all spending in the window


@dataclass
class Merchant:
    key: str
    name: str
    cents: int
    count: int
    previous_cents: int
    new: bool


@dataclass
class TrendSeries:
    key: str
    name: str
    color: str
    values: list[int]


@dataclass
class AccountTotal:
    label: str
    income_cents: int
    expense_cents: int


@dataclass
class Insight:
    tone: str  # good | bad | neutral
    text: str


@dataclass
class Analysis:
    month: str
    income_cents: int
    expense_cents: int
    previous_income_cents: int
    previous_expense_cents: int
    savings_rate: float | None
    income_sources: list[Slice]
    payers: list[Slice]
    expenses: list[Slice]  # top-level categories with their sub-categories
    accounts: list[AccountTotal]
    days: list[DayTotal]
    weekdays: list[WeekdayTotal]
    merchants: list[Merchant]
    trend_months: list[str]
    trend: list[TrendSeries]
    insights: list[Insight]


Row = tuple[date, int, str, int | None, str, AccountType]


def _rows(session: Session, owner: OwnerFilter, start: date, end: date) -> list[Row]:
    stmt = base_query(
        select(
            Transaction.date,
            Transaction.amount_cents,
            Transaction.description,
            Transaction.category_id,
            Account.institution,
            Account.type,
        ),
        owner,
    ).where(Transaction.date >= start, Transaction.date < end)
    return [tuple(r) for r in session.execute(stmt)]  # type: ignore[misc]


def _brl(cents: int) -> str:
    text = f"{abs(cents) / 100:,.0f}".replace(",", ".")
    return f"R$ {text}"


def analyze(session: Session, owner: OwnerFilter, year: int, month: int, today: date) -> Analysis:
    start, end = month_bounds(year, month)
    py, pm = shift_month(year, month, -1)
    prev_start, prev_end = month_bounds(py, pm)
    rows = _rows(session, owner, start, end)
    prev_rows = _rows(session, owner, prev_start, prev_end)

    cats = {c.id: c for c in session.scalars(select(Category))}

    def top_of(category_id: int | None) -> Category | None:
        c = cats.get(category_id) if category_id else None
        while c is not None and c.parent_id and c.parent_id in cats:
            c = cats[c.parent_id]
        return c

    # -- income sources and payers ------------------------------------------------------------
    sources: dict[str, Slice] = {}
    payers: dict[str, Slice] = {}
    for _, cents, desc, cat_id, *_ in rows:
        if cents <= 0:
            continue
        cat = cats.get(cat_id) if cat_id else None
        if cat is not None and cat.kind == CategoryKind.EXPENSE:
            cat = None  # a refund that kept an expense category still counts as income here
        label = income_source(desc, cat.name if cat else None)
        s = sources.setdefault(label, Slice(label, label, SOURCE_COLORS[label]))
        s.cents += cents
        s.count += 1
        name = payer_name(desc)
        p = payers.setdefault(name.lower(), Slice(name.lower(), name, SOURCE_COLORS[label]))
        p.cents += cents
        p.count += 1
    for _, cents, desc, cat_id, *_ in prev_rows:
        if cents > 0:
            cat = cats.get(cat_id) if cat_id else None
            label = income_source(
                desc, cat.name if cat and cat.kind != CategoryKind.EXPENSE else None
            )
            if label in sources:
                sources[label].previous_cents += cents

    # -- expenses: top-level categories with children -------------------------------------------
    tops: dict[int, Slice] = {}
    for period, attr in ((rows, "cents"), (prev_rows, "previous_cents")):
        for _, cents, _, cat_id, *_ in period:
            if cents >= 0:
                continue
            top = top_of(cat_id)
            key = top.id if top else 0
            parent = tops.setdefault(
                key,
                Slice(
                    str(key),
                    top.name if top else "A categorizar",
                    top.color if top else UNCATEGORIZED_COLOR,
                ),
            )
            setattr(parent, attr, getattr(parent, attr) - cents)
            if attr == "cents":
                parent.count += 1
                child_cat = cats.get(cat_id) if cat_id else None
                child_name = (
                    child_cat.name if child_cat and child_cat.parent_id else "Sem subcategoria"
                )
                child = next((c for c in parent.children if c.label == child_name), None)
                if child is None:
                    child = Slice(f"{key}:{child_name}", child_name, parent.color)
                    parent.children.append(child)
                child.cents -= cents
                child.count += 1
    expenses = sorted((t for t in tops.values() if t.cents), key=lambda s: -s.cents)
    for t in expenses:
        t.children.sort(key=lambda c: -c.cents)

    # -- accounts ---------------------------------------------------------------------------------
    by_account: dict[str, AccountTotal] = {}
    for _, cents, _, _, inst, kind in rows:
        bank = re.sub(r"^banco\s+", "", inst, flags=re.IGNORECASE)
        label = f"{bank} · {ACCOUNT_KIND.get(kind, kind.value)}"
        acc = by_account.setdefault(label, AccountTotal(label, 0, 0))
        if cents > 0:
            acc.income_cents += cents
        else:
            acc.expense_cents -= cents

    # -- calendar -------------------------------------------------------------------------------
    days = {
        start + timedelta(days=i): DayTotal(start + timedelta(days=i))
        for i in range((end - start).days)
    }
    for day, cents, *_ in rows:
        d = days[day]
        if cents < 0:
            d.expense_cents -= cents
            d.count += 1
        else:
            d.income_cents += cents

    # -- weekday pattern over the last 12 weeks up to the end of this month (or today) -----------
    window_end = min(end, today + timedelta(days=1))
    window_start = window_end - timedelta(weeks=12)
    sums = [0] * 7
    for day, cents, *_ in _rows(session, owner, window_start, window_end):
        if cents < 0:
            sums[day.weekday()] -= cents
    occurrences = [0] * 7
    cursor = window_start
    while cursor < window_end:
        occurrences[cursor.weekday()] += 1
        cursor += timedelta(days=1)
    total_window = sum(sums) or 1
    weekdays = [
        WeekdayTotal(
            i,
            WEEKDAY_NAMES[i],
            sums[i] // occurrences[i] if occurrences[i] else 0,
            round(sums[i] / total_window, 4),
        )
        for i in range(7)
    ]

    # -- merchants ------------------------------------------------------------------------------
    merchants: dict[str, Merchant] = {}
    for _, cents, desc, *_ in rows:
        if cents >= 0:
            continue
        mkey = merchant_key(desc) or desc.lower()
        merchant = merchants.setdefault(mkey, Merchant(mkey, _pretty(desc), 0, 0, 0, True))
        merchant.cents -= cents
        merchant.count += 1
    seen_before: set[str] = set()
    for day, cents, desc, *_ in _rows(session, owner, start - timedelta(days=90), start):
        if cents < 0:
            mkey = merchant_key(desc) or desc.lower()
            seen_before.add(mkey)
            if prev_start <= day < prev_end and mkey in merchants:
                merchants[mkey].previous_cents -= cents
    for merchant in merchants.values():
        merchant.new = merchant.key not in seen_before
    top_merchants = sorted(merchants.values(), key=lambda x: -x.cents)[:12]

    # -- 6-month trend of the biggest categories -------------------------------------------------
    trend_months: list[str] = []
    per_month: list[dict[int, int]] = []
    for back in range(5, -1, -1):
        ty, tm = shift_month(year, month, -back)
        ts, te = month_bounds(ty, tm)
        trend_months.append(f"{ty:04d}-{tm:02d}")
        bucket: dict[int, int] = defaultdict(int)
        for _, cents, _, cat_id, *_ in rows if back == 0 else _rows(session, owner, ts, te):
            if cents < 0:
                top = top_of(cat_id)
                bucket[top.id if top else 0] -= cents
        per_month.append(bucket)
    overall: dict[int, int] = defaultdict(int)
    for bucket in per_month:
        for k, v in bucket.items():
            overall[k] += v
    biggest = [k for k, _ in sorted(overall.items(), key=lambda kv: -kv[1])[:5]]
    trend = []
    for k in biggest:
        cat = cats.get(k)
        trend.append(
            TrendSeries(
                str(k),
                cat.name if cat else "A categorizar",
                cat.color if cat else UNCATEGORIZED_COLOR,
                [b.get(k, 0) for b in per_month],
            )
        )
    others = [sum(v for kk, v in b.items() if kk not in biggest) for b in per_month]
    if any(others):
        trend.append(TrendSeries("others", "Outras", OTHERS_COLOR, others))

    income = sum(c for _, c, *_ in rows if c > 0)
    expense = -sum(c for _, c, *_ in rows if c < 0)
    prev_income = sum(c for _, c, *_ in prev_rows if c > 0)
    prev_expense = -sum(c for _, c, *_ in prev_rows if c < 0)
    rate = round((income - expense) / income, 4) if income else None

    analysis = Analysis(
        month=f"{year:04d}-{month:02d}",
        income_cents=income,
        expense_cents=expense,
        previous_income_cents=prev_income,
        previous_expense_cents=prev_expense,
        savings_rate=rate,
        income_sources=sorted(sources.values(), key=lambda s: -s.cents),
        payers=sorted(payers.values(), key=lambda s: -s.cents)[:10],
        expenses=expenses,
        accounts=sorted(by_account.values(), key=lambda a: -(a.income_cents + a.expense_cents)),
        days=list(days.values()),
        weekdays=weekdays,
        merchants=top_merchants,
        trend_months=trend_months,
        trend=trend,
        insights=[],
    )
    analysis.insights = _insights(analysis, start <= today < end, today)
    return analysis


def _insights(a: Analysis, current: bool, today: date) -> list[Insight]:
    out: list[Insight] = []
    if a.savings_rate is not None:
        pct = round(a.savings_rate * 100)
        if pct >= 20:
            out.append(
                Insight(
                    "good",
                    f"Você guardou {pct}% do que entrou "
                    f"({_brl(a.income_cents - a.expense_cents)}).",
                )
            )
        elif pct < 0:
            out.append(
                Insight(
                    "bad", f"Gastou {_brl(a.expense_cents - a.income_cents)} a mais do que entrou."
                )
            )
        else:
            out.append(Insight("neutral", f"Sobraram {pct}% das entradas."))
    risers = [e for e in a.expenses if e.previous_cents and e.cents - e.previous_cents > 5000]
    risers.sort(key=lambda e: -(e.cents - e.previous_cents))
    if risers and not current:
        e = risers[0]
        out.append(
            Insight(
                "bad",
                f"{e.label} subiu {_brl(e.cents - e.previous_cents)} em relação ao mês anterior.",
            )
        )
    fallers = [e for e in a.expenses if e.previous_cents - e.cents > 5000]
    fallers.sort(key=lambda e: -(e.previous_cents - e.cents))
    if fallers and not current:
        e = fallers[0]
        out.append(
            Insight(
                "good",
                f"{e.label} caiu {_brl(e.previous_cents - e.cents)} em relação ao mês anterior.",
            )
        )
    if a.expenses and a.expense_cents:
        top = a.expenses[0]
        out.append(
            Insight(
                "neutral",
                f"{top.label} foi {round(100 * top.cents / a.expense_cents)}% dos gastos.",
            )
        )
    heavy = max(a.weekdays, key=lambda w: w.average_cents)
    if heavy.average_cents and heavy.share > 0.2:
        out.append(
            Insight(
                "neutral",
                f"{heavy.label} é o dia em que você mais gasta "
                f"(média de {_brl(heavy.average_cents)}).",
            )
        )
    new = [m for m in a.merchants if m.new and m.cents >= 5000]
    if new:
        names = ", ".join(m.name for m in new[:3])
        out.append(Insight("neutral", f"Lugares novos este mês: {names}."))
    biggest_day = max(a.days, key=lambda d: d.expense_cents, default=None)
    if biggest_day and biggest_day.expense_cents and a.expense_cents:
        share = biggest_day.expense_cents / a.expense_cents
        if share > 0.25:
            out.append(
                Insight(
                    "neutral",
                    f"{biggest_day.day:%d/%m} concentrou {round(share * 100)}% dos gastos do mês.",
                )
            )
    return out
