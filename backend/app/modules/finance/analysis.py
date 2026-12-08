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
from app.config import get_settings
from app.modules.finance.insights import base_query, month_bounds, shift_month
from app.modules.finance.models import Account, AccountType, Category, CategoryKind, Transaction
from app.modules.finance.recurring import (
    ACQUIRER_PREFIXES,
    LOCATION_WORDS,
    NOISE_WORDS,
    _pretty,
    brand,
    merchant_key,
)
from app.modules.finance.report import ACCOUNT_KIND, looks_like_person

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
    "Do próprio titular": "#6a4ce2",
    "Outras entradas": "#94a3b8",
}
OWN = "Do próprio titular"
REFUNDS = "Estornos e reembolsos"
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


# Document numbers (CPF/CNPJ, masked or not) and account numbers inside descriptions.
_DOC = re.compile(r"[\d*][\d.*/\-]{4,}[\d*]")
# Bank wording around the name of the other side of a Pix/transfer.
_FILLER = {
    "pix", "recebido", "recebida", "enviado", "enviada", "transferencia", "transf", "ted",
    "doc", "de", "da", "do", "para", "com", "saldo", "credito", "debito", "pagamento",
    "recebimento", "conta", "favorecido", "remetente", "origem", "destino",
}  # fmt: skip
_TRANSFER_WORDS = re.compile(r"\b(pix|ted|doc|transf\w*)\b")


_SMALL_WORDS = {"de", "da", "do", "das", "dos", "e", "a", "o", "em", "na", "no", "para", "com"}
_ROMAN = {"ii", "iii", "iv", "vi", "vii", "viii", "ix", "xi", "xii"}
# First words that mark a shop or a place, not a person ("Mercadinho Bom Jesus", "Fortaleza
# Bebidas"), compared without accents.
_PLACE_WORDS = {
    "mercadinho", "mercearia", "minimercado", "padaria", "panificadora", "drogaria", "lanchonete",
    "pizzaria", "acougue", "hortifruti", "comercial", "casa", "emporio", "sorveteria", "barbearia",
    "pet", "otica", "papelaria", "conveniencia", "churrascaria", "cafe", "cafeteria", "lavanderia",
    "studio", "estudio", "espaco", "centro", "rede", "atacadao", "atacado", "deposito", "armazem",
    "fortaleza", "eusebio", "aquiraz", "caucaia", "maracanau", "sobral", "juazeiro", "recife",
    "natal", "salvador", "brasilia", "rio", "sao", "santa", "santo", "nossa", "paroquia", "box",
    "quiosque", "bistro", "sushi", "temakeria", "hamburgueria", "burguer", "burger", "acai",
    "doceria", "confeitaria", "boutique", "magazine", "ponto", "central", "super", "mini",
    "contabilidade", "contabil", "consultoria", "advocacia", "advogados", "assessoria",
    "escritorio", "construtora", "oficina", "salao", "estetica", "provedor", "conta", "loja",
    "streaming", "condominio", "colegio", "curso", "instituto", "faculdade", "universidade",
    "associacao", "sindicato", "cooperativa", "auto", "moto", "veiculos", "imoveis", "exemplo",
    "servicos", "solucoes", "tecnologia", "digital", "telecom", "internet", "eventos", "festas",
}  # fmt: skip


def title_pt(text: str) -> str:
    """Title Case in Portuguese: small words in lower case, roman numerals in upper case."""
    out = []
    for i, word in enumerate(text.split()):
        plain = _plain(word).strip(".,")
        if plain in _ROMAN:
            out.append(word.upper())
        elif i > 0 and plain in _SMALL_WORDS:
            out.append(word.lower())
        else:
            out.append(word[:1].upper() + word[1:].lower())
    return " ".join(out)


_NOT_NAME_WORDS = (
    _PLACE_WORDS
    | ACQUIRER_PREFIXES
    | NOISE_WORDS
    | {"gateway", "pix", "pagamento", "pagamentos", "pay", "payments", "ted", "doc", "boleto"}
)


def is_person(name: str) -> bool:
    words = [_plain(w) for w in name.split()]
    if not words or len(words[0]) < 3 or any(w in _NOT_NAME_WORDS for w in words):
        return False
    return looks_like_person(name)


def counterparty(description: str) -> tuple[str, bool] | None:
    """The other side of a Pix/transfer, cleaned (no document digits, no bank wording), and
    whether it looks like a person. None when the text is not a Pix/transfer or has no name."""
    if not _TRANSFER_WORDS.search(_plain(description)):
        return None
    text = re.sub(r"\s+com\s+saldo.*$", "", description, flags=re.IGNORECASE)
    text = re.sub(r"\bon\s*line\b", " ", _DOC.sub(" ", text), flags=re.IGNORECASE)
    words = [w for w in re.split(r"[\s\-:|/,;]+", text) if w and not w.isdigit()]
    while words and _plain(words[0]) in _FILLER:
        words.pop(0)
    while words and _plain(words[-1]) in _FILLER:
        words.pop()
    if not words:
        return None
    name = " ".join(words)
    person = is_person(name)
    return (title_pt(name) if person else name[:40]), person


def short_person(name: str) -> str:
    """ "Maria Souza Lima" -> "Maria L." (enough to recognize, less personal data on screen)."""
    words = [w for w in name.split() if _plain(w) not in {"de", "da", "do", "das", "dos", "e"}]
    if len(words) < 2:
        return name
    return f"{title_pt(words[0])} {words[-1][0].upper()}."


def is_own_name(name: str, owner_names: list[str]) -> bool:
    tokens = set(_plain(name).split())
    for owner in owner_names:
        wanted = {w for w in _plain(owner).split() if w not in {"de", "da", "do", "das", "dos"}}
        if wanted and wanted <= tokens:
            return True
    return False


def payer_name(description: str) -> str:
    """Who sent the money: the person/company of a Pix, else a cleaned description."""
    found = counterparty(description)
    if found:
        name, person = found
        return short_person(name) if person else name
    if _TRANSFER_WORDS.search(_plain(description)):
        return "Sem identificação"
    if is_person(tidy_company(_DOC.sub(" ", description))):
        return short_person(
            tidy_company(_DOC.sub(" ", description))
        )  # a Pix/transfer whose text carries no name
    text = re.sub(r"\bon\s*line\b", " ", _DOC.sub(" ", description), flags=re.IGNORECASE)
    if re.search(r"\b(estorno|reembolso|cashback|devolu)", _plain(text)):
        rest = re.sub(
            r"\b(estorno|reembolso|cashback|devolu\w*|de|da|do|compra|credito)\b",
            " ",
            _plain(text),
        ).strip()
        return f"Estorno · {_pretty(rest)}" if rest else "Estornos"
    pretty = _pretty(text).strip()
    if not pretty or _plain(pretty) in _FILLER:
        return "Sem identificação"
    return pretty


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
    person: bool = False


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
    # Current month only: entries dated after today (installments, scheduled), not counted above.
    through: date | None
    scheduled_income_cents: int
    scheduled_expense_cents: int
    own_names_configured: bool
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


# Big everyday merchants whose card descriptions vary a lot ("IFD*", "IFOOD.COM AGENCIA…").
# Kept apart from recurring.BRANDS so they are never taken for subscriptions.
_EVERYDAY = (
    (re.compile(r"\b(ifood|ifd)\b"), "ifood", "iFood"),
    (re.compile(r"\buber\b"), "uber", "Uber"),
    (re.compile(r"\b99\s*(app|pop|tecnologia|taxi)"), "99", "99"),
    (re.compile(r"rappi"), "rappi", "Rappi"),
    (re.compile(r"\bmercado\s*livre|\bmercadolivre"), "mercadolivre", "Mercado Livre"),
    (re.compile(r"\bshopee\b"), "shopee", "Shopee"),
    (re.compile(r"\b(aliexpress|alibaba)\b"), "aliexpress", "AliExpress"),
    (re.compile(r"\bshein\b"), "shein", "Shein"),
)


_COMPANY_SUFFIX = {"ltda", "sa", "s a", "me", "eireli", "epp", "mei", "cia", "n", "s"}


def tidy_company(name: str) -> str:
    """ "PAY2ALL INSTITUICAO DE PAGAMENTO LTDA." -> "Pay2all Instituicao de Pagamento";
    "ENEIDESANTOS FORTALEZA BRA" -> "Eneidesantos"."""
    words = [w for w in re.sub(r"[.,]", " ", name).split() if not w.isdigit()]
    while len(words) > 1:
        last = _plain(words[-1])
        if last in _ROMAN:
            break
        # Country/city codes at the end ("FORTALEZA BRA"), but a whole word like "Brasil"
        # may be part of the name ("Sorte Mais Brasil").
        location = last in LOCATION_WORDS and (len(last) <= 3 or last == "fortaleza")
        if last in _COMPANY_SUFFIX or location or len(words[-1]) <= 2:
            words.pop()
            continue
        break
    if len(words) > 1 and _plain(" ".join(words[-2:])) == "s a":
        words = words[:-2]
    text = " ".join(words)
    # Keep deliberate mixed case inside a word ("iFood", "PicPay"); fix everything else.
    if any(re.search(r"[a-zà-ÿ][A-ZÀ-Ý]", w) for w in words):
        return text[:40]
    return title_pt(text)[:40]


def _merchant(description: str) -> tuple[str, str, bool]:
    """Grouping key, display name and whether it is a person (Pix to someone)."""
    plain = re.sub(r"[^a-z0-9 ]+", " ", _plain(description))
    for pattern, key, name in _EVERYDAY:
        if pattern.search(plain):
            return key, name, False
    known = brand(description)
    if known:
        return known[0], known[1], False
    owners = get_settings().owner_name_list
    found = counterparty(description)
    if found is None and _TRANSFER_WORDS.search(_plain(description)):
        return "pix:none", "Pix sem identificação", False
    if found:
        name, person = found
        if owners and is_own_name(name, owners):
            return "own", "Você mesmo (outra conta)", True
        return f"cp:{_plain(name)}", short_person(name) if person else tidy_company(name), person
    bare = tidy_company(_DOC.sub(" ", description))
    if owners and is_own_name(bare, owners):
        return "own", "Você mesmo (outra conta)", True
    if is_person(bare):
        return f"cp:{_plain(bare)}", short_person(bare), True
    key = merchant_key(re.sub(r"[.\-/]", " ", description))
    pretty = tidy_company(_pretty(re.sub(r"\.com\b", "", description)))
    tail = _plain(description.split()[-1]) if description.split() else ""
    if tail in {"brasil", "brazil"} and tail not in _plain(pretty):
        pretty = f"{pretty} {tail}"  # a word like "Brasil" that is part of the name
    if len(pretty.split()) < 2:  # _pretty dropped a leading city name: keep the whole name
        words = re.sub(r"[*#]+", " ", description).split()
        while len(words) > 1 and _plain(words[0]) in ACQUIRER_PREFIXES:
            words.pop(0)
        pretty = tidy_company(" ".join(words))
    pretty = title_pt(pretty)
    return key or description.lower(), pretty, False


def display_name(description: str) -> str:
    """A short, clean label for one transaction (tables in reports)."""
    key, name, person = _merchant(description)
    if person and key != "own":
        found = counterparty(description)
        return f"Pix para {name}" if found else name
    return name


def analyze(session: Session, owner: OwnerFilter, year: int, month: int, today: date) -> Analysis:
    start, end = month_bounds(year, month)
    py, pm = shift_month(year, month, -1)
    prev_start, prev_end = month_bounds(py, pm)
    current = start <= today < end
    all_rows = _rows(session, owner, start, end)
    # In the current month, count only what already happened; later-dated entries (card
    # installments, scheduled payments) are reported apart.
    rows = [r for r in all_rows if not current or r[0] <= today]
    later = [r for r in all_rows if current and r[0] > today]
    prev_rows = _rows(session, owner, prev_start, prev_end)
    owners = get_settings().owner_name_list

    def source_of(row: Row) -> str:
        _, _, desc, cat_id, _, kind = row
        if kind == AccountType.CREDIT_CARD:
            return REFUNDS  # money back on a card is a refund/cashback, not income
        cat = cats.get(cat_id) if cat_id else None
        if cat is not None and cat.kind == CategoryKind.EXPENSE:
            cat = None  # a refund that kept an expense category still counts as income here
        found = counterparty(desc)
        if found and owners and is_own_name(found[0], owners):
            return OWN
        return income_source(desc, cat.name if cat else None)

    cats = {c.id: c for c in session.scalars(select(Category))}

    def top_of(category_id: int | None) -> Category | None:
        c = cats.get(category_id) if category_id else None
        while c is not None and c.parent_id and c.parent_id in cats:
            c = cats[c.parent_id]
        return c

    # -- income sources and payers ------------------------------------------------------------
    sources: dict[str, Slice] = {}
    payers: dict[str, Slice] = {}
    for row in rows:
        cents, desc = row[1], row[2]
        if cents <= 0:
            continue
        label = source_of(row)
        s = sources.setdefault(label, Slice(label, label, SOURCE_COLORS[label]))
        s.cents += cents
        s.count += 1
        name = "Você mesmo (outra conta)" if label == OWN else payer_name(desc)
        if label == REFUNDS and not name.startswith("Estorno"):
            name = "Estornos e créditos"
        p = payers.setdefault(name.lower(), Slice(name.lower(), name, SOURCE_COLORS[label]))
        p.cents += cents
        p.count += 1
    for row in prev_rows:
        cents = row[1]
        if cents > 0:
            label = source_of(row)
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
        mkey, mname, person = _merchant(desc)
        merchant = merchants.setdefault(mkey, Merchant(mkey, mname, 0, 0, 0, True, person))
        merchant.cents -= cents
        merchant.count += 1
    seen_before: set[str] = set()
    for day, cents, desc, *_ in _rows(session, owner, start - timedelta(days=90), start):
        if cents < 0:
            mkey = _merchant(desc)[0]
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
        through=today if current else None,
        scheduled_income_cents=sum(r[1] for r in later if r[1] > 0),
        scheduled_expense_cents=-sum(r[1] for r in later if r[1] < 0),
        own_names_configured=bool(owners),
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
    analysis.insights = _insights(analysis, current, today)
    return analysis


def _insights(a: Analysis, current: bool, today: date) -> list[Insight]:
    out: list[Insight] = []
    if a.savings_rate is not None:
        pct = round(a.savings_rate * 100)
        if pct >= 20:
            out.append(
                Insight(
                    "good",
                    f"{'Até agora você guardou' if current else 'Você guardou'} {pct}% do que "
                    f"entrou ({_brl(a.income_cents - a.expense_cents)}).",
                )
            )
        elif pct < 0:
            out.append(
                Insight(
                    "bad",
                    f"{'Até agora gastou' if current else 'Gastou'} "
                    f"{_brl(a.expense_cents - a.income_cents)} a mais do que entrou.",
                )
            )
        else:
            out.append(
                Insight(
                    "neutral",
                    f"{'Até agora sobraram' if current else 'Sobraram'} {pct}% das entradas.",
                )
            )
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
    new = [m for m in a.merchants if m.new and not m.person and m.cents >= 5000]
    if new:
        names = ", ".join(m.name for m in new[:3])
        out.append(Insight("neutral", f"Lugares novos este mês: {names}."))
    biggest_day = max(a.days, key=lambda d: d.expense_cents, default=None)
    own = next((s for s in a.income_sources if s.label == OWN), None)
    if own:
        out.append(
            Insight(
                "neutral",
                f"{_brl(own.cents)} vieram de você mesmo (outra conta, talvez a PJ não conectada). "
                "Estão em entradas, separados como “Do próprio titular”.",
            )
        )
    if a.scheduled_expense_cents:
        out.append(
            Insight(
                "neutral",
                f"Já tem {_brl(a.scheduled_expense_cents)} em gastos lançados para depois de hoje "
                "(parcelas e agendamentos), fora dos números acima.",
            )
        )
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
