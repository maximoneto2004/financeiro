"""Wise API (read-only token): balances and activities, for accounts Meu Pluggy does not cover.

Meu Pluggy only lists Wise personal accounts; Brazilian business (CNPJ) accounts come straight
from the Wise API with a read-only personal API token. Statements need SCA for Brazilian accounts
(403), so the activity feed is used instead:

- GET /v2/profiles: personal and business profiles of the token's user
- GET /v4/profiles/{id}/balances?types=STANDARD: one balance per currency
- GET /v1/profiles/{id}/activities?since&size&nextCursor: received payments, transfers sent,
  deposits, conversions and card spending, with amounts as display strings such as
  "<positive>+ 1,000.00 USD</positive>" (primaryAmount) and, when two currencies are involved,
  the other side in secondaryAmount

Each balance becomes an account ("Wise USD", "Wise BRL"...). An activity becomes a transaction
in the balance it touched: money in uses the "+" amount; money out takes the balance-side
amount (secondaryAmount when present, as primaryAmount then is what the recipient got). The BRL
figure is the real one when the activity shows reais (e.g. USD sent to a Brazilian account), so
the matching Pix in the receiving bank pairs as an internal transfer; otherwise PTAX of the day.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.config import Settings
from app.core_models import AppMeta
from app.modules.finance.categorize import Categorizer
from app.modules.finance.fx import FxUnavailableError, RateBook, convert_cents
from app.modules.finance.invoices import refresh_tasks
from app.modules.finance.models import (
    Account,
    AccountType,
    CategorySource,
    InternalStatus,
    OwnerType,
    Source,
    Transaction,
    TransactionStatus,
)
from app.modules.finance.transfers import detect_internal_transfers

log = logging.getLogger(__name__)

LAST_RUN_KEY = "wise_last_sync"
PAGE_SIZE = 100
KEPT_STATUSES = {"COMPLETED": TransactionStatus.POSTED, "PENDING": TransactionStatus.PENDING}
_TAGS = re.compile(r"<[^>]+>")
_AMOUNT = re.compile(r"([+\-\u2212])?\s*([\d.,]+)\s*([A-Z]{3})")


class WiseError(RuntimeError):
    pass


@dataclass(frozen=True)
class Money:
    cents: int  # always positive; direction comes from `inflow`
    currency: str
    inflow: bool


def parse_amount(text: str | None) -> Money | None:
    """'<positive>+ 1,234.56 USD</positive>' -> Money(123456, 'USD', inflow=True)."""
    if not text:
        return None
    plain = _TAGS.sub("", text).strip()
    match = _AMOUNT.search(plain)
    if not match:
        return None
    sign, number, currency = match.groups()
    try:
        value = Decimal(number.replace(",", ""))
    except InvalidOperation:
        return None
    cents = int((value * 100).quantize(Decimal("1")))
    inflow = sign == "+" or "<positive>" in text
    return Money(abs(cents), currency, inflow)


def clean_text(text: str | None) -> str:
    return re.sub(r"\s+", " ", _TAGS.sub("", text or "")).strip()


@dataclass(frozen=True)
class WiseEntry:
    """One balance movement read from an activity."""

    external_id: str
    profile_id: int
    currency: str  # balance currency
    cents: int  # signed, in the balance currency
    brl_cents: int | None  # signed real BRL figure when the activity shows one
    day: date
    description: str
    status: TransactionStatus
    internal: bool = False


def entries_from_activity(
    activity: dict[str, Any], profile_id: int, tz: ZoneInfo
) -> list[WiseEntry]:
    status = KEPT_STATUSES.get(str(activity.get("status", "")).upper())
    if status is None:
        return []  # cancelled, refunded, failed...
    primary = parse_amount(activity.get("primaryAmount"))
    secondary = parse_amount(activity.get("secondaryAmount"))
    if primary is None:
        return []
    stamp = str(activity.get("createdOn") or activity.get("updatedOn") or "")
    try:
        day = datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(tz).date()
    except ValueError:
        return []
    kind = str(activity.get("type", "")).upper()
    title = clean_text(activity.get("title"))
    detail = clean_text(activity.get("description"))
    description = (f"{detail} - {title}" if detail and title else title or detail or "Wise")[:255]
    ident = f"wise-{activity.get('id')}"

    if "CONVERSION" in kind and secondary is not None:
        # Money moved between two Wise balances: one out, one in, both internal.
        source, target = (secondary, primary) if primary.inflow else (primary, secondary)
        brl = _brl(source, target)
        return [
            WiseEntry(
                ident + "-out",
                profile_id,
                source.currency,
                -source.cents,
                -brl if brl is not None else None,
                day,
                description,
                status,
                True,
            ),
            WiseEntry(
                ident + "-in",
                profile_id,
                target.currency,
                target.cents,
                brl,
                day,
                description,
                status,
                True,
            ),
        ]
    if primary.inflow:
        brl = primary.cents if primary.currency == "BRL" else None
        return [
            WiseEntry(
                ident, profile_id, primary.currency, primary.cents, brl, day, description, status
            )
        ]
    side = secondary or primary  # what left the balance
    brl = _brl(primary, secondary)
    return [
        WiseEntry(
            ident,
            profile_id,
            side.currency,
            -side.cents,
            -brl if brl is not None else None,
            day,
            description,
            status,
        )
    ]


def _brl(*amounts: Money | None) -> int | None:
    for money in amounts:
        if money is not None and money.currency == "BRL":
            return money.cents
    return None


class WiseClient:
    def __init__(self, settings: Settings, http: httpx.Client | None = None) -> None:
        if not settings.wise_configured:
            raise WiseError("Wise não configurada: preencha WISE_API_TOKEN no .env")
        token = settings.wise_api_token.get_secret_value().strip()
        self.http = http or httpx.Client(base_url=settings.wise_base_url, timeout=30)
        self.http.headers["Authorization"] = f"Bearer {token}"

    def close(self) -> None:
        self.http.close()

    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        response = self.http.get(path, params=params)
        if response.status_code == 401:
            raise WiseError("A Wise recusou o token (401): gere outro token somente leitura")
        if response.status_code >= 400:
            raise WiseError(f"A Wise respondeu {response.status_code} em {path.split('/')[2]}")
        return response.json()

    def profiles(self) -> list[dict[str, Any]]:
        data = self._get("/v2/profiles")
        return list(data) if isinstance(data, list) else []

    def balances(self, profile_id: int) -> list[dict[str, Any]]:
        data = self._get(f"/v4/profiles/{profile_id}/balances", {"types": "STANDARD"})
        return list(data) if isinstance(data, list) else []

    def activities(self, profile_id: int, since: date) -> Iterator[dict[str, Any]]:
        params: dict[str, Any] = {"since": f"{since.isoformat()}T00:00:00.000Z", "size": PAGE_SIZE}
        while True:
            data = self._get(f"/v1/profiles/{profile_id}/activities", params)
            yield from data.get("activities", [])
            cursor = data.get("cursor")
            if not cursor:
                return
            params = {**params, "nextCursor": cursor}


def _account_external_id(profile_id: int, currency: str) -> str:
    return f"wise-{profile_id}-{currency}"


def _owner(profile: dict[str, Any]) -> OwnerType:
    return OwnerType.PJ if str(profile.get("type", "")).upper() == "BUSINESS" else OwnerType.PF


class WiseSync:
    def __init__(
        self,
        session: Session,
        client: WiseClient,
        settings: Settings,
        rates: RateBook | None = None,
    ) -> None:
        self.session = session
        self.client = client
        self.settings = settings
        self.rates = rates or RateBook(session)
        self.categorizer = Categorizer(session)
        self.today = clock.today()
        self.tz = ZoneInfo(settings.timezone)

    def _account(self, profile: dict[str, Any], currency: str) -> Account:
        external_id = _account_external_id(int(profile["id"]), currency)
        account = self.session.scalar(select(Account).where(Account.external_id == external_id))
        if account is None:
            account = Account(
                external_id=external_id,
                institution="Wise",
                name=f"Wise {currency}",
                type=AccountType.CHECKING,
                owner_type=_owner(profile),
                source=Source.WISE_API,
                currency=currency,
                active=True,
            )
            self.session.add(account)
            self.session.flush()
        return account

    def _load_rates(self, currency: str) -> None:
        if currency != "BRL":
            self.rates.load(currency, self.today - timedelta(days=self.settings.sync_history_days))

    def _store_balance(self, account: Account, balance: dict[str, Any]) -> None:
        value = (balance.get("amount") or {}).get("value")
        if value is None:
            return
        cents = int((Decimal(str(value)) * 100).quantize(Decimal("1")))
        if account.currency == "BRL":
            account.balance_cents, account.balance_original_cents = cents, None
        else:
            account.balance_original_cents = cents
            account.balance_cents = convert_cents(
                cents, self.rates.rate(account.currency, self.today)
            )
        account.balance_updated_at = datetime.now(UTC)

    def _since(self, profile_id: int) -> date:
        has_history = self.session.scalar(
            select(Transaction.id)
            .join(Account)
            .where(Account.external_id.like(f"wise-{profile_id}-%"))
            .limit(1)
        )
        days = self.settings.sync_window_days if has_history else self.settings.sync_history_days
        return self.today - timedelta(days=max(days, 30))

    def _upsert(self, profile: dict[str, Any], entry: WiseEntry) -> bool:
        account = self._account(profile, entry.currency)
        self._load_rates(entry.currency)
        if entry.brl_cents is not None:
            amount = entry.brl_cents
        elif entry.currency == "BRL":
            amount = entry.cents
        else:
            amount = convert_cents(entry.cents, self.rates.rate(entry.currency, entry.day))
        tx = self.session.scalar(
            select(Transaction).where(Transaction.external_id == entry.external_id)
        )
        created = tx is None
        if tx is None:
            tx = Transaction(external_id=entry.external_id, source=Source.WISE_API)
            self.session.add(tx)
        tx.account_id = account.id
        tx.date = entry.day
        tx.amount_cents = amount
        tx.currency = entry.currency
        tx.original_amount_cents = entry.cents if entry.currency != "BRL" else None
        tx.description = entry.description
        tx.raw_description = entry.description
        tx.status = entry.status
        if created or tx.category_source != CategorySource.USER:
            if entry.internal:
                tx.category_id = self.categorizer.internal_transfer_id
                tx.category_source = CategorySource.DEFAULT
            else:
                match = self.categorizer.categorize(
                    entry.description, entry.description, amount_cents=amount
                )
                tx.category_id, tx.category_source = match.category_id, match.source
        if created and entry.internal and tx.internal_status is None:
            tx.is_internal_transfer = True
            tx.internal_status = InternalStatus.AUTO
        return created

    def run(self) -> tuple[int, int]:
        """Returns (accounts, new transactions)."""
        accounts = created = 0
        for profile in self.client.profiles():
            profile_id = int(profile["id"])
            for balance in self.client.balances(profile_id):
                currency = str(balance.get("currency", "")).upper()
                if not currency:
                    continue
                self._load_rates(currency)
                self._store_balance(self._account(profile, currency), balance)
                accounts += 1
            since = self._since(profile_id)
            for activity in self.client.activities(profile_id, since):
                for entry in entries_from_activity(activity, profile_id, self.tz):
                    created += self._upsert(profile, entry)
        self.session.flush()
        return accounts, created


def run_wise_sync(session: Session, settings: Settings, client: WiseClient | None = None) -> int:
    """Sync Wise, remember the outcome for the status screen, and pair transfers."""
    own_client = client is None
    started = datetime.now(UTC).isoformat(timespec="seconds")
    try:
        active = client or WiseClient(settings)
        try:
            accounts, created = WiseSync(session, active, settings).run()
        finally:
            if own_client:
                active.close()
        detect_internal_transfers(session, since=clock.today() - timedelta(days=90))
        refresh_tasks(session)
        _remember(session, {"at": started, "new": created, "accounts": accounts, "error": None})
        session.commit()
        return created
    except (WiseError, FxUnavailableError, httpx.HTTPError) as exc:
        session.rollback()
        message = (
            str(exc) if not isinstance(exc, httpx.HTTPError) else "Falha de conexão com a Wise"
        )
        _remember(session, {"at": started, "new": 0, "accounts": None, "error": message})
        session.commit()
        raise WiseError(message) from exc


def last_run(session: Session) -> dict[str, Any] | None:
    meta = session.get(AppMeta, LAST_RUN_KEY)
    return json.loads(meta.value) if meta else None


def _remember(session: Session, data: dict[str, Any]) -> None:
    meta = session.get(AppMeta, LAST_RUN_KEY)
    if meta is None:
        session.add(AppMeta(key=LAST_RUN_KEY, value=json.dumps(data)))
    else:
        meta.value = json.dumps(data)
