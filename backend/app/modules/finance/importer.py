"""Statement import: OFX and CSV files parsed locally, previewed, then saved without duplicates.

Every imported row gets a deterministic external_id, so importing the same file twice is a no-op.
Rows that look like a transaction already in the account from another source (same date, amount
and a similar description, e.g. synced by Pluggy) are flagged as possible duplicates and skipped
by default.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.finance.categorize import Categorizer
from app.modules.finance.models import Account, AccountType, Source, Transaction


class ImportError_(ValueError):
    """The file could not be understood."""


@dataclass
class ParsedRow:
    date: date
    amount_cents: int
    description: str
    external_id: str
    status: str = "new"  # new | duplicate | possible_duplicate


@dataclass
class ParsedFile:
    format: str  # ofx | csv
    rows: list[ParsedRow]
    columns: list[str] = field(default_factory=list)
    mapping: dict[str, str | None] = field(default_factory=dict)
    account_hint: str | None = None


def decode(content: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content.decode("latin-1")


def parse_amount(text: str) -> int:
    """'1.234,56', '-1234.56', 'R$ 10,00', '(10,00)' → cents."""
    raw = re.sub(r"\s", "", text.replace("R$", ""))  # also drops non-breaking spaces
    negative = raw.startswith("-") or (raw.startswith("(") and raw.endswith(")"))
    if raw.endswith("D") or raw.endswith("-"):
        negative = True
    raw = raw.strip("()+-CD")
    if not raw:
        raise ImportError_("valor vazio")
    if "," in raw and "." in raw:
        if raw.rfind(",") > raw.rfind("."):
            raw = raw.replace(".", "").replace(",", ".")
        else:
            raw = raw.replace(",", "")
    elif "," in raw:
        raw = raw.replace(".", "").replace(",", ".")
    try:
        value = Decimal(raw)
    except InvalidOperation as exc:
        raise ImportError_(f"valor inválido: {text!r}") from exc
    cents = int((value * 100).quantize(Decimal("1")))
    return -cents if negative else cents


DATE_FORMATS = ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d")


def parse_date(text: str) -> date:
    value = text.strip()[:10]
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    raise ImportError_(f"data inválida: {text!r}")


def _id(prefix: str, *parts: object) -> str:
    digest = hashlib.sha1("|".join(str(p) for p in parts).encode()).hexdigest()[:20]
    return f"{prefix}-{digest}"


# -- OFX --------------------------------------------------------------------------------------


def _tag(block: str, name: str) -> str | None:
    match = re.search(rf"<{name}>([^<\r\n]*)", block, re.IGNORECASE)
    return match.group(1).strip() if match else None


def parse_ofx(text: str) -> ParsedFile:
    """Parse OFX 1.x (SGML) and 2.x (XML): only the fields we need, with plain regexes."""
    blocks = re.findall(
        r"<STMTTRN>(.*?)(?=</STMTTRN>|<STMTTRN>|</BANKTRANLIST>)", text, re.I | re.S
    )
    if not blocks:
        raise ImportError_("nenhuma transação encontrada no OFX")
    account = _tag(text, "ACCTID")
    rows: list[ParsedRow] = []
    for block in blocks:
        posted, amount = _tag(block, "DTPOSTED"), _tag(block, "TRNAMT")
        if not posted or not amount:
            continue
        day = datetime.strptime(posted[:8], "%Y%m%d").date()
        cents = parse_amount(amount)
        name, memo = _tag(block, "NAME") or "", _tag(block, "MEMO") or ""
        parts = [name] + ([memo] if memo and memo != name else [])
        description = " - ".join(p for p in parts if p) or "Sem descrição"
        fitid = _tag(block, "FITID") or _id("row", day, cents, description)
        rows.append(ParsedRow(day, cents, description[:255], f"ofx-{account or 'x'}-{fitid}"))
    return ParsedFile(format="ofx", rows=rows, account_hint=account)


# -- CSV --------------------------------------------------------------------------------------

COLUMN_HINTS: dict[str, tuple[str, ...]] = {
    "date": ("data lancamento", "data", "date", "dt"),
    "description": (
        "descricao",
        "historico",
        "lancamento",
        "description",
        "memo",
        "estabelecimento",
    ),
    "amount": ("valor", "amount", "quantia", "value"),
    "debit": ("debito", "saida", "debit"),
    "credit": ("credito", "entrada", "credit"),
}


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", text.lower()).strip()


def guess_mapping(columns: list[str]) -> dict[str, str | None]:
    mapping: dict[str, str | None] = {}
    taken: set[str] = set()
    for key, hints in COLUMN_HINTS.items():
        mapping[key] = None
        for hint in hints:
            found = next((c for c in columns if c not in taken and hint in _norm(c)), None)
            if found:
                mapping[key] = found
                taken.add(found)
                break
    return mapping


def parse_csv(text: str, mapping: dict[str, str | None] | None = None) -> ParsedFile:
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        raise ImportError_("arquivo vazio")
    # Bank exports often start with a few lines of account info: find the header row.
    header_index = 0
    for i, line in enumerate(lines[:15]):
        if "data" in _norm(line) or "date" in _norm(line):
            header_index = i
            break
    body = "\n".join(lines[header_index:])
    delimiter = ";" if body.count(";") >= body.count(",") / 2 else ","
    reader = csv.DictReader(io.StringIO(body), delimiter=delimiter)
    columns = [c.strip() for c in reader.fieldnames or [] if c]
    resolved = {**guess_mapping(columns), **{k: v for k, v in (mapping or {}).items() if v}}
    if not resolved.get("date") or not resolved.get("description"):
        return ParsedFile(format="csv", rows=[], columns=columns, mapping=resolved)
    if not resolved.get("amount") and not (resolved.get("debit") or resolved.get("credit")):
        return ParsedFile(format="csv", rows=[], columns=columns, mapping=resolved)

    rows: list[ParsedRow] = []
    seen: dict[tuple[date, int, str], int] = {}
    for record in reader:
        record = {(k or "").strip(): (v or "").strip() for k, v in record.items()}
        raw_date = record.get(resolved["date"] or "", "")
        if not raw_date:
            continue
        try:
            day = parse_date(raw_date)
            if resolved.get("amount"):
                cents = parse_amount(record.get(resolved["amount"] or "", ""))
            else:
                debit = record.get(resolved.get("debit") or "", "")
                credit = record.get(resolved.get("credit") or "", "")
                cents = parse_amount(credit) if credit else -abs(parse_amount(debit))
        except ImportError_:
            continue  # totals and footer lines
        description = record.get(resolved["description"] or "", "") or "Sem descrição"
        key = (day, cents, description)
        occurrence = seen.get(key, 0)  # two identical rows on the same day are both real
        seen[key] = occurrence + 1
        rows.append(
            ParsedRow(
                day, cents, description[:255], _id("csv", day, cents, description, occurrence)
            )
        )
    return ParsedFile(format="csv", rows=rows, columns=columns, mapping=resolved)


def parse_file(
    filename: str, content: bytes, mapping: dict[str, str | None] | None = None
) -> ParsedFile:
    text = decode(content)
    if filename.lower().endswith((".ofx", ".qfx")) or "<OFX>" in text.upper():
        return parse_ofx(text)
    return parse_csv(text, mapping)


# -- dedupe and save --------------------------------------------------------------------------


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{3,}", _norm(text))}


def mark_duplicates(session: Session, account: Account, parsed: ParsedFile) -> None:
    if not parsed.rows:
        return
    ids = {r.external_id for r in parsed.rows}
    existing_ids = set(
        session.scalars(select(Transaction.external_id).where(Transaction.external_id.in_(ids)))
    )
    lo = min(r.date for r in parsed.rows) - timedelta(days=2)
    hi = max(r.date for r in parsed.rows) + timedelta(days=2)
    others = session.execute(
        select(Transaction.date, Transaction.amount_cents, Transaction.description).where(
            Transaction.account_id == account.id,
            Transaction.date.between(lo, hi),
            Transaction.external_id.not_in(ids),
        )
    ).all()
    by_amount: dict[int, list[tuple[date, str]]] = {}
    for day, cents, desc in others:
        by_amount.setdefault(cents, []).append((day, desc))
    for row in parsed.rows:
        if row.external_id in existing_ids:
            row.status = "duplicate"
            continue
        for day, desc in by_amount.get(row.amount_cents, []):
            close = abs((day - row.date).days) <= 2
            if close and (day == row.date or _words(desc) & _words(row.description)):
                row.status = "possible_duplicate"
                break


def save_rows(session: Session, account: Account, rows: list[ParsedRow]) -> int:
    categorizer = Categorizer(session)
    existing = set(
        session.scalars(
            select(Transaction.external_id).where(
                Transaction.external_id.in_([r.external_id for r in rows])
            )
        )
    )
    created = 0
    for row in rows:
        if row.external_id in existing:
            continue
        match = categorizer.categorize(
            row.description,
            row.description,
            is_card=account.type == AccountType.CREDIT_CARD,
            amount_cents=row.amount_cents,
        )
        session.add(
            Transaction(
                external_id=row.external_id,
                account_id=account.id,
                date=row.date,
                amount_cents=row.amount_cents,
                description=row.description,
                raw_description=row.description,
                category_id=match.category_id,
                category_source=match.source,
                source=Source.FILE,
            )
        )
        existing.add(row.external_id)
        created += 1
    session.flush()
    return created
