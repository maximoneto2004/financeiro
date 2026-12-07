"""Recurring charges (subscriptions) and AI spending, detected from the spending history.

Outflows are grouped by a normalized merchant key (acquirer prefixes and city/country suffixes
removed, known brands collapsed). A group, or a price band inside it (one merchant such as Apple
can bill several subscriptions), is recurring when:
- the gaps between charges follow a weekly, monthly or yearly cadence and the amounts stay within
  a tolerance (USD subscriptions vary with the exchange rate and IOF); or
- it was charged in at least 3 of the last 4 months with similar monthly totals.

AI tools are tracked separately and always shown, aggregated by month, because usage-based
billing (API credits, several charges a month) has no regular cadence.
"""

from __future__ import annotations

import itertools
import re
import statistics
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.api.deps import OwnerFilter
from app.modules.finance.defaults import category_paths
from app.modules.finance.insights import base_query
from app.modules.finance.models import Category, RecurringCharge, Transaction

LOOKBACK_DAYS = 400
AMOUNT_TOLERANCE = 0.30
BAND_GAP = 0.15  # amounts further apart than this split a merchant into price bands
AI_CATEGORY = "Assinaturas/IA"
AI_WINDOW_DAYS = 90

# (pattern on the normalized description, brand key, display name, is AI)
BRANDS: tuple[tuple[str, str, str, bool], ...] = (
    (r"\b(anthropic|claude)", "anthropic", "Anthropic (Claude)", True),
    (r"\b(openai|chatgpt)", "openai", "OpenAI (ChatGPT)", True),
    (r"\bcursor\b", "cursor", "Cursor", True),
    (r"\b(github copilot|copilot)\b", "copilot", "GitHub Copilot", True),
    (r"\bmidjourney", "midjourney", "Midjourney", True),
    (r"\bperplexity", "perplexity", "Perplexity", True),
    (r"\belevenlabs", "elevenlabs", "ElevenLabs", True),
    (r"\bgemini\b", "gemini", "Google Gemini", True),
    (r"\bmanus\b", "manus", "Manus", True),
    (r"\blovable", "lovable", "Lovable", True),
    (r"\bapple ?com|\bapple\b|\bitunes", "apple", "Apple", False),
    (r"\bgoogle", "google", "Google", False),
    (r"\b(amazon|amzn)", "amazon", "Amazon", False),
    (r"\bnetflix", "netflix", "Netflix", False),
    (r"\bspotify", "spotify", "Spotify", False),
    (r"\bhbo", "hbo max", "HBO Max", False),
    (r"\bdisney", "disney", "Disney+", False),
    (r"\bhetzner", "hetzner", "Hetzner", False),
    (r"\badobe", "adobe", "Adobe", False),
    (r"\bmicrosoft|\bmsft", "microsoft", "Microsoft", False),
    (r"\bdigitalocean|\bdigital ocean", "digitalocean", "DigitalOcean", False),
    (r"\bgithub", "github", "GitHub", False),
)
_BRANDS = [(re.compile(p), key, name, ai) for p, key, name, ai in BRANDS]
# Card descriptions often glue words ("EBN*HELPHBOMAXCOM"): also look inside words for brand
# names long enough not to match by accident.
_GLUED = [
    (re.compile(p.replace(r"\b", "")), key, name, ai)
    for p, key, name, ai in BRANDS
    if len(key.replace(" ", "")) >= 5
] + [(re.compile(r"hbomax|hbo ?max"), "hbo max", "HBO Max", False)]
AI_NAMES = {key: name for _, key, name, ai in BRANDS if ai}
BRAND_KEYS = {key for _, key, _, _ in BRANDS}
SUBSCRIPTIONS_CATEGORY = "Assinaturas"

ACQUIRER_PREFIXES = {
    "ebn", "dm", "ppro", "pg", "pp", "ec", "pag", "mp", "ifd", "iz", "dl", "mlp", "sumup",
    "paypal", "pagseguro", "pagbank", "mercadopago", "stone", "cielo", "rede", "getnet", "ton",
}  # fmt: skip
NOISE_WORDS = {
    "compra", "debito", "credito", "cartao", "pagamento", "pgto", "assinatura", "parcela",
    "com", "www", "http", "https", "internacional", "int", "bill", "sub", "subscription",
}  # fmt: skip
LOCATION_WORDS = {
    "br", "bra", "brasil", "brazil", "usa", "us", "irl", "nld", "gbr", "uk", "de", "fr", "ca",
    "ny", "sp", "rj", "san", "francisco", "sao", "paulo", "rio", "janeiro", "dublin", "amsterdam",
    "london", "seattle", "cupertino", "mountain", "view", "barueri", "osasco", "curitiba",
    "fortaleza", "campinas", "luxembourg", "lu", "singapore", "sg",
}  # fmt: skip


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
MONTHLY = CADENCES[1]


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
    dates: list[date] = field(default_factory=list)

    def active_on(self, day: date) -> bool:
        """Whether the charge was running on `day` (for reports about a past period)."""
        before = [d for d in self.dates if d <= day]
        if not before:
            return False
        cadence = next(c for c in CADENCES if c.key == self.cadence)
        return (day - before[-1]).days <= cadence.max_days + 10


@dataclass
class AiTool:
    key: str
    name: str
    monthly_cents: int  # average of the last 90 days
    last_date: date
    charges: int  # in the last 90 days
    months: list[tuple[str, int]] = field(default_factory=list)  # last 6 months: (YYYY-MM, cents)


Row = tuple[date, int, str, int | None]  # date, positive cents, description, category id


def _normalize(description: str) -> str:
    text = unicodedata.normalize("NFKD", description).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z]{2,}", text))


def brand(description: str) -> tuple[str, str, bool] | None:
    text = _normalize(description)
    for pattern, key, name, ai in _BRANDS:
        if pattern.search(text):
            return key, name, ai
    squashed = text.replace(" ", "")
    for pattern, key, name, ai in _GLUED:
        if pattern.search(squashed):
            return key, name, ai
    return None


def merchant_key(description: str) -> str:
    found = brand(description)
    if found:
        return found[0]
    words = [w for w in _normalize(description).split() if w not in NOISE_WORDS]
    while words and words[0] in ACQUIRER_PREFIXES:
        words.pop(0)
    while words and words[-1] in LOCATION_WORDS:
        words.pop()
    return " ".join(words[:3])


def _pretty(description: str) -> str:
    cleaned = re.sub(r"[*#]+", " ", description)
    cleaned = re.sub(r"\b\d{3,}\b", "", cleaned)
    words = cleaned.split()

    def plain(word: str) -> str:
        return _normalize(word).strip()

    while len(words) > 1 and plain(words[0]) in ACQUIRER_PREFIXES | LOCATION_WORDS | NOISE_WORDS:
        words.pop(0)
    while len(words) > 1 and plain(words[-1]) in LOCATION_WORDS:
        words.pop()
    cleaned = " ".join(words)
    return cleaned[:60].title() or description[:60]


def _cadence(gaps: list[int]) -> Cadence | None:
    if not gaps:
        return None
    for cadence in CADENCES:
        hits = sum(cadence.min_days <= g <= cadence.max_days for g in gaps)
        if hits / len(gaps) >= 0.75:
            return cadence
    return None


def _bands(rows: list[Row]) -> list[list[Row]]:
    """Split one merchant's charges into price bands (sorted by date inside each band)."""
    ordered = sorted(rows, key=lambda r: r[1])
    bands: list[list[Row]] = [[ordered[0]]]
    for row in ordered[1:]:
        previous = bands[-1][-1][1]
        if row[1] - previous > previous * BAND_GAP:
            bands.append([])
        bands[-1].append(row)
    return [sorted(b, key=lambda r: r[0]) for b in bands]


def _plan_changes(bands: list[list[Row]]) -> list[list[list[Row]]]:
    """Chain price bands that follow one another in time (a plan change, not two products)."""
    chains: list[list[list[Row]]] = []
    for band in sorted(bands, key=lambda b: b[0][0]):
        for chain in chains:
            last = chain[-1]
            gap = (band[0][0] - last[-1][0]).days
            if 0 < gap <= MONTHLY.max_days:
                chain.append(band)
                break
        else:
            chains.append([band])
    return chains


def _evaluate_chain(chain: list[list[Row]], today: date) -> tuple[Cadence, int] | None:
    """A plan change: cadence over the whole history, amount from the current price."""
    rows = sorted((r for band in chain for r in band), key=lambda r: r[0])
    current = chain[-1]
    gaps = [(b[0] - a[0]).days for a, b in itertools.pairwise(rows)]
    cadence = _cadence(gaps)
    recent = [r[1] for r in current[-3:]]
    if cadence:
        return cadence, round(sum(recent) / len(recent))
    months = {_month(r[0]) for r in rows}
    if sum(m in months for m in _last_months(today, 4)) >= 3:
        return MONTHLY, round(sum(recent) / len(recent))
    return None


def _month(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def _last_months(today: date, count: int) -> list[str]:
    out = []
    year, month = today.year, today.month
    for _ in range(count):
        out.append(f"{year:04d}-{month:02d}")
        year, month = (year - 1, 12) if month == 1 else (year, month - 1)
    return out


def _evaluate(rows: list[Row], today: date, *, lenient: bool) -> tuple[Cadence, int] | None:
    """Cadence and typical amount when the rows look like one recurring charge.

    `lenient` (known subscription brands and the Assinaturas category) also accepts charges
    billed in most recent months without a fixed day or price.
    """
    if len(rows) < 2:
        return None
    days = [r[0] for r in rows]
    cadence = _cadence([(b - a).days for a, b in itertools.pairwise(days)])
    amounts = [r[1] for r in rows]
    if cadence and not (cadence.key == "weekly" and len(rows) < 4):
        typical = statistics.median(amounts)
        if all(abs(a - typical) <= typical * cadence.tolerance for a in amounts[-6:]):
            recent = amounts[-3:]
            return cadence, round(sum(recent) / len(recent))
    if not lenient:
        return None
    # Billed in >= 3 of the last 4 months (irregular days, usage-based amounts).
    per_month: dict[str, int] = {}
    for day, cents, *_ in rows:
        per_month[_month(day)] = per_month.get(_month(day), 0) + cents
    totals = [per_month[m] for m in _last_months(today, 4) if m in per_month]
    if len(totals) >= 3:
        typical = statistics.median(totals)
        if all(t <= typical * 2 and t >= typical / 2 for t in totals):
            return MONTHLY, round(typical)
    return None


def _groups(session: Session, owner: OwnerFilter, today: date) -> dict[str, list[Row]]:
    stmt = base_query(
        select(Transaction.date, Transaction.amount_cents, Transaction.description, Category.id),
        owner,
    ).where(
        Transaction.amount_cents < 0,
        Transaction.date >= today - timedelta(LOOKBACK_DAYS),
        Transaction.date <= today,  # future card installments are not charges yet
        # Installment purchases repeat monthly but are not subscriptions.
        Transaction.installment_total.is_(None) | (Transaction.installment_total <= 1),
    )
    groups: dict[str, list[Row]] = {}
    for day, cents, desc, category_id in session.execute(stmt.order_by(Transaction.date)):
        key = merchant_key(desc)
        if key:
            groups.setdefault(key, []).append((day, -cents, desc, category_id))
    return groups


def detect_recurring(
    session: Session, owner: OwnerFilter = OwnerFilter.ALL, today: date | None = None
) -> list[Charge]:
    """Recurring charges as seen on `today` (default: now; reports pass the period end)."""
    today = today or clock.today()
    paths = {v: k for k, v in category_paths(session).items()}
    overrides = {o.key: o for o in session.scalars(select(RecurringCharge))}
    charges: list[Charge] = []
    subscription_ids = {
        v for k, v in category_paths(session).items() if k.startswith(SUBSCRIPTIONS_CATEGORY)
    }
    for key, rows in _groups(session, owner, today).items():
        lenient = key in BRAND_KEYS or any(r[3] in subscription_ids for r in rows)
        candidates: list[tuple[str, list[Row]]] = [(key, rows)]
        if lenient and len(rows) >= 3:
            # Several subscriptions under one merchant (Apple, Google): one charge per price band.
            chains = _plan_changes(_bands(rows))
            if len(chains) == 1 and len(chains[0]) > 1 and _evaluate(rows, today, lenient=True):
                chains = []  # one charge with a varying price: keep the whole group
            evaluated: list[tuple[str, list[Row], tuple[Cadence, int]]] = []
            for chain in chains:
                band = sorted((r for b in chain for r in b), key=lambda r: r[0])
                found = (
                    _evaluate(chain[0], today, lenient=True)
                    if len(chain) == 1
                    else _evaluate_chain(chain, today)
                )
                if found is not None:
                    median = round(statistics.median(r[1] for r in chain[-1]) / 100)
                    evaluated.append((f"{key} #{median}", band, found))
            if len(evaluated) >= 2 or (evaluated and _evaluate(rows, today, lenient=True) is None):
                for charge_key, band, (cadence, average) in evaluated:
                    charges.append(
                        _charge(charge_key, band, cadence, average, today, paths, overrides)
                    )
                continue
        for charge_key, band in candidates:
            found = _evaluate(band, today, lenient=lenient)
            if found is None:
                continue
            cadence, average = found
            charges.append(_charge(charge_key, band, cadence, average, today, paths, overrides))
    # One active price band of a brand needs no "(R$ ...)" in its name.
    bands: dict[str, int] = {}
    for c in charges:
        if " #" in c.key and c.active:
            base = c.key.split(" #")[0]
            bands[base] = bands.get(base, 0) + 1
    for c in charges:
        base = c.key.split(" #")[0]
        has_custom = c.key in overrides and overrides[c.key].name
        if " #" in c.key and bands.get(base, 0) <= 1 and not has_custom:
            c.name = c.name.rsplit(" (", 1)[0]
    charges.sort(key=lambda c: (not c.active, c.ignored, -c.monthly_cents))
    return charges


def _charge(
    key: str,
    rows: list[Row],
    cadence: Cadence,
    average: int,
    today: date,
    paths: dict[int, str],
    overrides: dict[str, RecurringCharge],
) -> Charge:
    last = rows[-1]
    category = paths.get(last[3]) if last[3] is not None else None
    found = brand(last[2])
    is_ai = (category or "").startswith(AI_CATEGORY) or bool(found and found[2])
    override = overrides.get(key)
    name = found[1] if found else _pretty(last[2])
    if " #" in key:
        name = f"{name} ({_brl_short(average)})"
    return Charge(
        key=key,
        name=override.name if override and override.name else name,
        category=category,
        cadence=cadence.key,
        cadence_label=cadence.label,
        average_cents=average,
        monthly_cents=round(average * 30.44 / cadence.days),
        last_date=last[0],
        next_date=last[0] + timedelta(days=round(cadence.days)),
        occurrences=len(rows),
        active=(today - last[0]).days <= cadence.max_days + 10,
        is_ai=is_ai,
        ignored=bool(override and override.ignored),
        dates=[r[0] for r in rows],
    )


def _brl_short(cents: int) -> str:
    return f"R$ {cents / 100:.2f}".replace(".", ",")


def ai_spending(
    session: Session, owner: OwnerFilter = OwnerFilter.ALL, today: date | None = None
) -> list[AiTool]:
    """Every AI tool charged in the lookback, with monthly totals, cadence or not."""
    today = today or clock.today()
    ai_category_ids = {v for k, v in category_paths(session).items() if k.startswith(AI_CATEGORY)}
    months = list(reversed(_last_months(today, 6)))
    window_start = today - timedelta(days=AI_WINDOW_DAYS)
    tools: list[AiTool] = []
    for key, rows in _groups(session, owner, today).items():
        ai_rows = [r for r in rows if key in AI_NAMES or r[3] in ai_category_ids]
        if not ai_rows:
            continue
        per_month: dict[str, int] = {}
        for day, cents, *_ in ai_rows:
            per_month[_month(day)] = per_month.get(_month(day), 0) + cents
        recent = [r for r in ai_rows if r[0] > window_start]
        found = brand(ai_rows[-1][2])
        tools.append(
            AiTool(
                key=key,
                name=found[1] if found else _pretty(ai_rows[-1][2]),
                monthly_cents=round(sum(r[1] for r in recent) * 30.44 / AI_WINDOW_DAYS),
                last_date=ai_rows[-1][0],
                charges=len(recent),
                months=[(m, per_month.get(m, 0)) for m in months],
            )
        )
    tools.sort(key=lambda t: -t.monthly_cents)
    return tools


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
