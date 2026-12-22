"""Pluggy synchronization: items -> accounts -> transactions, recorded in `sync_runs`.

Rules this module guarantees:
- Deduplication by external_id (the Pluggy transaction id); re-running never duplicates.
- A category the user set by hand (category_source=user) is never overwritten.
- Data refreshes at Pluggy about once every 24h, so a manual sync is skipped when no item has
  new data since the last successful run.
- Expired authorizations are detected and stored so the UI can warn about them.
- Nothing sensitive is logged: only counts and ids.
"""

from __future__ import annotations

import calendar
import logging
import re
import threading
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import clock
from app.config import Settings
from app.core_models import AppMeta
from app.modules.finance.categorize import Categorizer
from app.modules.finance.demo import clear_demo_data, has_demo_data
from app.modules.finance.fx import FxUnavailableError, RateBook, convert_cents
from app.modules.finance.goals import record_snapshot
from app.modules.finance.models import (
    Account,
    AccountType,
    CategorySource,
    InternalStatus,
    OwnerType,
    PluggyItemState,
    Source,
    SyncRun,
    SyncStatus,
    Transaction,
    TransactionStatus,
)
from app.modules.finance.pluggy.client import PluggyAPIError, PluggyClient
from app.modules.finance.pluggy.schemas import PluggyAccount, PluggyItem, PluggyTransaction
from app.modules.finance.transfers import detect_internal_transfers

log = logging.getLogger(__name__)

EXPIRED_CODES = {"USER_AUTHORIZATION_EXPIRED", "USER_AUTHORIZATION_REVOKED"}
PJ_HINTS = re.compile(r"\b(pj|empresas?|business|mei|ltda|cnpj)\b", re.IGNORECASE)
MIN_INTERVAL = timedelta(hours=24)
ITEM_NOT_FOUND = (
    "Item não encontrado na Pluggy. Confira se o itemId é o da aplicação (Demo → Connected Items,"
    " conector MeuPluggy), e não o id que aparece no site meu.pluggy.ai."
)

_lock = threading.Lock()


class SyncBusyError(Exception):
    pass


@dataclass
class ItemResult:
    item_id: str
    ok: bool
    expired: bool = False
    accounts: int = 0
    new_transactions: int = 0
    updated_transactions: int = 0
    error: str | None = None


@dataclass
class SyncResult:
    run_id: int | None
    status: SyncStatus
    message: str
    items: list[ItemResult] = field(default_factory=list)


def to_cents(value: float | None) -> int:
    if value is None:
        return 0
    return int(Decimal(str(value)).quantize(Decimal("0.01"), ROUND_HALF_UP) * 100)


def _sign(tx: PluggyTransaction, cents: int) -> int:
    """Negative = money out. Pluggy's `type` is authoritative (card charges come positive)."""
    cents = abs(cents)
    return -cents if tx.type.upper() == "DEBIT" else cents


def signed_cents(tx: PluggyTransaction, account_currency: str = "BRL") -> int:
    """Signed amount in the account's currency.

    `amount` is in the transaction's own currency (`currencyCode`); for international
    transactions Pluggy also sends `amountInAccountCurrency` (e.g. a USD charge on a BRL card:
    amount 15.00 USD, amountInAccountCurrency 89.54 BRL, the bank's conversion).
    """
    value = tx.amount
    tx_currency = (tx.currencyCode or account_currency).upper()
    if tx_currency != account_currency and tx.amountInAccountCurrency is not None:
        value = tx.amountInAccountCurrency
    return _sign(tx, to_cents(value))


@dataclass(frozen=True)
class Amounts:
    amount_cents: int  # BRL
    currency: str
    original_cents: int | None  # in `currency` when it is not BRL


def transaction_amounts(
    tx: PluggyTransaction, account_currency: str, rate: Decimal | None = None
) -> Amounts:
    """BRL amount plus the original currency figure. `rate` (BRL per unit of the account's
    currency, PTAX of the day) is needed only for accounts not in BRL."""
    account_currency = account_currency.upper()
    tx_currency = (tx.currencyCode or account_currency).upper()
    in_account = signed_cents(tx, account_currency)
    if account_currency == "BRL":
        if tx_currency == "BRL":
            return Amounts(in_account, "BRL", None)
        return Amounts(in_account, tx_currency, _sign(tx, to_cents(tx.amount)))
    if rate is None:
        raise FxUnavailableError(f"cotação {account_currency}/BRL indisponível")
    return Amounts(convert_cents(in_account, rate), account_currency, in_account)


def is_item_expired(item: PluggyItem) -> bool:
    code = item.error.code if item.error else None
    if code in EXPIRED_CODES or item.executionStatus in EXPIRED_CODES:
        return True
    return bool(item.consentExpiresAt and item.consentExpiresAt <= datetime.now(UTC))


def guess_owner(account: PluggyAccount, connector_name: str | None) -> OwnerType:
    digits = re.sub(r"\D", "", account.taxNumber or "")
    if len(digits) == 14:
        return OwnerType.PJ
    if len(digits) == 11:
        return OwnerType.PF
    text = " ".join(filter(None, [connector_name, account.name, account.marketingName]))
    return OwnerType.PJ if PJ_HINTS.search(text) else OwnerType.PF


KNOWN_INSTITUTIONS: tuple[tuple[str, str], ...] = (
    (r"\binter\b", "Banco Inter"),
    (r"picpay", "PicPay"),
    (r"nu ?bank|\bnu pagamentos", "Nubank"),
    (r"ita[uú]", "Itaú"),
    (r"bradesco", "Bradesco"),
    (r"santander", "Santander"),
    (r"caixa", "Caixa"),
    (r"banco do brasil|\bbb\b", "Banco do Brasil"),
    (r"\bc6\b", "C6 Bank"),
    (r"mercado ?pago", "Mercado Pago"),
    (r"\bwise\b", "Wise"),
    (r"sicoob", "Sicoob"),
    (r"sicredi", "Sicredi"),
    (r"\bxp\b", "XP"),
    (r"btg", "BTG Pactual"),
    (r"neon", "Neon"),
    (r"pagbank|pagseguro", "PagBank"),
)


def known_institution(*texts: str | None) -> str | None:
    for text in texts:
        if not text:
            continue
        for pattern, name in KNOWN_INSTITUTIONS:
            if re.search(pattern, text, re.IGNORECASE):
                return name
    return None


def item_institution(accounts: list[PluggyAccount], connector_name: str | None) -> str:
    """One institution name for every account of an item.

    Meu Pluggy items report the MeuPluggy connector instead of the bank, and card accounts are
    often named only by their product ("GOLD"), so look for a known bank in any account label,
    preferring bank accounts, before falling back to the bank account's own name.
    """
    if connector_name and "pluggy" not in connector_name.lower():
        return connector_name
    ordered = sorted(accounts, key=lambda a: a.type.upper() != "BANK")
    for account in ordered:
        found = known_institution(account.name, account.marketingName, account.owner)
        if found:
            return found
    if ordered:
        first = ordered[0]
        return first.name or first.marketingName or "Open Finance"
    return "Open Finance"


FULL_RESYNC_KEY = "finance_full_resync_v3"  # set after one full re-read (foreign currency fix)


def add_months(day: date, months: int) -> date:
    index = day.year * 12 + day.month - 1 + months
    year, month = divmod(index, 12)
    last = calendar.monthrange(year, month + 1)[1]
    return date(year, month + 1, min(day.day, last))


def _number(remote: PluggyTransaction) -> int | None:
    return remote.creditCardMetadata.installmentNumber if remote.creditCardMetadata else None


def _total(remote: PluggyTransaction) -> int | None:
    return remote.creditCardMetadata.totalInstallments if remote.creditCardMetadata else None


def _amount_clusters(rows: list[PluggyTransaction]) -> list[list[PluggyTransaction]]:
    """Split rows into groups of similar amounts (the last installment may differ by cents)."""
    ordered = sorted(rows, key=lambda r: abs(r.amount))
    clusters: list[list[PluggyTransaction]] = [[ordered[0]]]
    for row in ordered[1:]:
        previous = abs(clusters[-1][-1].amount)
        if abs(row.amount) - previous > max(previous * 0.05, 0.05):
            clusters.append([])
        clusters[-1].append(row)
    return clusters


def installment_dates(remotes: list[PluggyTransaction], is_card: bool) -> dict[str, date]:
    """New dates for card installments that Pluggy returns on the purchase date.

    Some banks send every installment of a purchase (the future ones as PENDING) dated on the
    purchase day, which would count the whole purchase in one month. With installment numbers,
    rows of one purchase (same description and number of installments, similar amount, no
    repeated number) are dated purchase + (n - 1) months, the purchase being the date of
    installment 1. This only happens when at least two installments share a date; banks that
    already date each installment by its bill are left untouched. Rows without numbers that share
    description, amount and date on a card are spread the same way when some are pending
    (posted first).
    """
    if not is_card:
        return {}
    out: dict[str, date] = {}
    numbered: dict[tuple[str, int], list[PluggyTransaction]] = {}
    plain: dict[tuple[str, float, date], list[PluggyTransaction]] = {}
    for remote in remotes:
        description = remote.description.strip().lower()
        total, number = _total(remote), _number(remote)
        if total and total > 1 and number:
            numbered.setdefault((description, total), []).append(remote)
        else:
            plain.setdefault((description, remote.amount, remote.date.date()), []).append(remote)

    for rows in numbered.values():
        for purchase in _amount_clusters(rows):
            numbers = [_number(r) or 0 for r in purchase]
            if len(set(numbers)) != len(numbers):
                # Two purchases look alike: fall back to rows that share a date.
                by_date: dict[date, list[PluggyTransaction]] = {}
                for r in purchase:
                    by_date.setdefault(r.date.date(), []).append(r)
                groups = [g for g in by_date.values() if len({_number(r) for r in g}) == len(g)]
            else:
                groups = [purchase]
            for group in groups:
                group_dates = [r.date.date() for r in group]
                if len(group) < 2 or len(set(group_dates)) == len(group_dates):
                    continue
                first = min(group, key=lambda r: _number(r) or 0)
                base = add_months(first.date.date(), 1 - (_number(first) or 1))
                for r in group:
                    target = add_months(base, (_number(r) or 1) - 1)
                    if target != r.date.date():
                        out[r.id] = target

    for rows in plain.values():
        if len(rows) < 2 or not any((r.status or "").upper() == "PENDING" for r in rows):
            continue
        base = rows[0].date.date()
        ordered = sorted(rows, key=lambda r: ((r.status or "").upper() == "PENDING", r.id))
        for offset, remote in enumerate(ordered[1:], start=1):
            out[remote.id] = add_months(base, offset)
    return out


def account_type(account: PluggyAccount) -> AccountType:
    if account.type.upper() == "CREDIT" or (account.subtype or "").upper() == "CREDIT_CARD":
        return AccountType.CREDIT_CARD
    if (account.subtype or "").upper() == "SAVINGS_ACCOUNT":
        return AccountType.SAVINGS
    return AccountType.CHECKING


def last_success(session: Session) -> SyncRun | None:
    return session.scalars(
        select(SyncRun)
        .where(SyncRun.status.in_([SyncStatus.SUCCESS, SyncStatus.PARTIAL]))
        .order_by(SyncRun.started_at.desc())
        .limit(1)
    ).first()


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


class Synchronizer:
    def __init__(
        self,
        session: Session,
        client: PluggyClient,
        settings: Settings,
        rates: RateBook | None = None,
    ) -> None:
        self.session = session
        self.client = client
        self.settings = settings
        self.categorizer = Categorizer(session)
        self.today = clock.today()
        self.rates = rates or RateBook(session)

    # -- items ------------------------------------------------------------------------------
    def _store_item(self, item: PluggyItem) -> PluggyItemState:
        state = self._item_state(item.id)
        state.connector_name = item.connector.name if item.connector else None
        state.status = item.status
        state.execution_status = item.executionStatus
        state.error_code = item.error.code if item.error else None
        if is_item_expired(item) and not state.error_code:
            state.error_code = "USER_AUTHORIZATION_EXPIRED"
        state.consent_expires_at = item.consentExpiresAt
        state.last_updated_at = item.lastUpdatedAt
        state.checked_at = datetime.now(UTC)
        return state

    # -- accounts ---------------------------------------------------------------------------
    def _upsert_account(
        self, remote: PluggyAccount, item: PluggyItem | None, item_id: str, institution: str
    ) -> Account:
        connector = item.connector.name if item and item.connector else None
        account = self.session.scalar(select(Account).where(Account.external_id == remote.id))
        if account is None and remote.number:
            # After re-authorization the item and account ids may change: match by number/type.
            account = self.session.scalar(
                select(Account).where(
                    Account.source == Source.PLUGGY,
                    Account.number == remote.number,
                    Account.type == account_type(remote),
                    # Multi-currency providers (Wise) may give one account per currency.
                    Account.currency == (remote.currencyCode or "BRL").upper(),
                )
            )
            if account is not None:
                account.external_id = remote.id
        if account is None:
            account = Account(
                external_id=remote.id,
                source=Source.PLUGGY,
                owner_type=guess_owner(remote, connector),
                active=True,
            )
            self.session.add(account)
        elif not account.owner_locked:
            account.owner_type = guess_owner(remote, connector)
        if not account.labels_locked:
            account.institution = institution
            account.name = remote.marketingName or remote.name
        account.type = account_type(remote)
        account.number = remote.number
        account.provider_item_id = item_id
        account.currency = (remote.currencyCode or "BRL").upper()
        if account.currency != "BRL":
            self.rates.load(
                account.currency, self.today - timedelta(self.settings.sync_history_days)
            )
        if remote.balance is not None:
            balance = to_cents(remote.balance)
            if account.type == AccountType.CREDIT_CARD:
                balance = -abs(balance)  # amount owed
            if account.currency == "BRL":
                account.balance_cents = balance
                account.balance_original_cents = None
            else:
                account.balance_original_cents = balance
                rate = self.rates.rate(account.currency, self.today)
                account.balance_cents = convert_cents(balance, rate)
            account.balance_updated_at = datetime.now(UTC)
        self.session.flush()
        return account

    # -- transactions -----------------------------------------------------------------------
    def _window_start(self, account: Account) -> date:
        has_history = self.session.scalar(
            select(Transaction.id).where(Transaction.account_id == account.id).limit(1)
        )
        full = not has_history or self.session.get(AppMeta, FULL_RESYNC_KEY) is None
        days = self.settings.sync_history_days if full else self.settings.sync_window_days
        return self.today - timedelta(days=days)

    def _sync_transactions(self, account: Account, remote_id: str) -> tuple[int, int]:
        date_from = self._window_start(account)
        # Card installments can be dated in future bill cycles: do not cut them off at today.
        date_to = None if account.type == AccountType.CREDIT_CARD else self.today
        remotes = list(self.client.iter_transactions(remote_id, date_from, date_to))
        dates = installment_dates(remotes, account.type == AccountType.CREDIT_CARD)
        seen: set[str] = set()
        new = updated = 0
        for remote in remotes:
            seen.add(remote.id)
            created = self._upsert_transaction(account, remote, dates.get(remote.id))
            new += created
            updated += not created
        self._drop_vanished_pending(account, date_from, seen)
        return new, updated

    def _find_existing(self, account: Account, remote: PluggyTransaction) -> Transaction | None:
        tx = self.session.scalar(select(Transaction).where(Transaction.external_id == remote.id))
        if tx is not None or not remote.providerId:
            return tx
        # Re-authorized items get new transaction ids; the institution's id stays the same.
        return self.session.scalar(
            select(Transaction).where(
                Transaction.account_id == account.id, Transaction.provider_id == remote.providerId
            )
        )

    def _upsert_transaction(
        self, account: Account, remote: PluggyTransaction, redated: date | None = None
    ) -> bool:
        tx = self._find_existing(account, remote)
        created = tx is None
        if tx is None:
            tx = Transaction(account_id=account.id, source=Source.PLUGGY)
            self.session.add(tx)
        tx.external_id = remote.id
        tx.account_id = account.id
        tx.provider_date = remote.date.date()
        tx.date = redated or tx.provider_date
        meta = remote.creditCardMetadata
        tx.installment_number = meta.installmentNumber if meta else None
        tx.installment_total = meta.totalInstallments if meta else None
        rate = None
        if account.currency != "BRL":
            rate = self.rates.rate(account.currency, remote.date.date())
        amounts = transaction_amounts(remote, account.currency, rate)
        tx.amount_cents = amounts.amount_cents
        tx.currency = amounts.currency
        tx.original_amount_cents = amounts.original_cents
        tx.description = (remote.description or "")[:255]
        tx.raw_description = (remote.descriptionRaw or remote.description or "")[:255]
        tx.provider_category = remote.category
        tx.provider_category_id = remote.categoryId
        tx.provider_id = remote.providerId
        tx.operation_type = remote.operationType
        pending = (remote.status or "").upper() == "PENDING"
        if redated is not None and redated <= self.today:
            pending = False  # an installment moved to a past bill has already been charged
        tx.status = TransactionStatus.PENDING if pending else TransactionStatus.POSTED
        if created or tx.category_source != CategorySource.USER:
            match = self.categorizer.categorize(
                tx.description,
                tx.raw_description,
                remote.category,
                remote.operationType,
                is_card=account.type == AccountType.CREDIT_CARD,
                amount_cents=tx.amount_cents,
            )
            tx.category_id = match.category_id
            tx.category_source = match.source
            if (
                created
                and match.category_id == self.categorizer.internal_transfer_id
                and tx.internal_status is None
            ):
                tx.is_internal_transfer = True
                tx.internal_status = InternalStatus.AUTO
        return created

    def _drop_vanished_pending(self, account: Account, date_from: date, seen: set[str]) -> None:
        """Pluggy may replace a pending transaction with a new id; drop the stale pending copy."""
        stale = self.session.scalars(
            select(Transaction).where(
                Transaction.account_id == account.id,
                Transaction.source == Source.PLUGGY,
                Transaction.status == TransactionStatus.PENDING,
                func.coalesce(Transaction.provider_date, Transaction.date) >= date_from,
            )
        ).all()
        for tx in stale:
            if tx.external_id not in seen:
                self.session.delete(tx)

    # -- item orchestration -----------------------------------------------------------------
    def _fetch_item(self, item_id: str) -> PluggyItem | None:
        """Item details, or None when Pluggy does not expose the item (404).

        Accounts and transactions are still readable by itemId in that case, so the sync
        goes on without the status/expiry metadata.
        """
        try:
            item = self.client.get_item(item_id)
        except PluggyAPIError as exc:
            if exc.status_code != 404:
                raise
            return None
        self._store_item(item)
        return item

    def _item_state(self, item_id: str) -> PluggyItemState:
        state = self.session.scalar(
            select(PluggyItemState).where(PluggyItemState.item_id == item_id)
        )
        if state is None:
            state = PluggyItemState(item_id=item_id)
            self.session.add(state)
        return state

    def record_item_result(self, result: ItemResult) -> None:
        state = self._item_state(result.item_id)
        state.last_error = result.error
        state.checked_at = datetime.now(UTC)
        if result.ok:
            state.last_synced_at = datetime.now(UTC)

    def sync_item(self, item_id: str) -> ItemResult:
        result = ItemResult(item_id=item_id, ok=False)
        item = self._fetch_item(item_id)
        if item is not None and is_item_expired(item):
            result.expired = True
            result.error = "Autorização do Meu Pluggy expirada"
            return result
        try:
            remote_accounts = self.client.list_accounts(item_id)
        except PluggyAPIError as exc:
            if exc.status_code in (400, 404):
                result.error = ITEM_NOT_FOUND
                return result
            raise
        if item is None and not remote_accounts:
            result.error = ITEM_NOT_FOUND
            return result
        connector = item.connector.name if item and item.connector else None
        institution = item_institution(remote_accounts, connector)
        for remote_account in remote_accounts:
            account = self._upsert_account(remote_account, item, item_id, institution)
            new, updated = self._sync_transactions(account, remote_account.id)
            result.accounts += 1
            result.new_transactions += new
            result.updated_transactions += updated
        result.ok = True
        return result

    def has_new_data(self) -> bool:
        """True when some item was refreshed at Pluggy after our last successful sync."""
        previous = last_success(self.session)
        if previous is None or self.session.get(AppMeta, FULL_RESYNC_KEY) is None:
            return True  # never synced, or a one-time full re-read is pending
        since = _aware(previous.started_at)
        if datetime.now(UTC) - since >= MIN_INTERVAL:
            return True
        for item_id in self.settings.pluggy_item_id_list:
            item = self._fetch_item(item_id)
            if item is None or item.lastUpdatedAt is None or _aware(item.lastUpdatedAt) > since:
                return True
        return False


def run_sync(
    session: Session, client: PluggyClient, settings: Settings, *, force: bool = False
) -> SyncResult:
    """Run one synchronization and record it in sync_runs. Raises SyncBusyError if running."""
    if not _lock.acquire(blocking=False):
        raise SyncBusyError()
    try:
        return _run(session, client, settings, force=force)
    finally:
        _lock.release()


def _run(session: Session, client: PluggyClient, settings: Settings, *, force: bool) -> SyncResult:
    sync = Synchronizer(session, client, settings)
    try:
        # A no-op check is not worth a row in the history (it happens after every restart).
        if not force and not sync.has_new_data():
            message = "Sem dados novos: a Pluggy atualiza cerca de 1x a cada 24h."
            return SyncResult(None, SyncStatus.SKIPPED, message)
    except PluggyAPIError as exc:
        run = SyncRun(status=SyncStatus.RUNNING)
        session.add(run)
        session.commit()
        return _fail(session, run, str(exc))

    run = SyncRun(status=SyncStatus.RUNNING)
    session.add(run)
    session.commit()

    results: list[ItemResult] = []
    for item_id in settings.pluggy_item_id_list:
        try:
            result = sync.sync_item(item_id)
            session.commit()
        except (PluggyAPIError, FxUnavailableError) as exc:
            session.rollback()
            log.warning("Pluggy sync failed for item %s…: %s", item_id[:8], exc)
            result = ItemResult(item_id=item_id, ok=False, error=str(exc))
        results.append(result)
        sync.record_item_result(result)
        session.commit()

    ok = [r for r in results if r.ok]
    if ok and has_demo_data(session):
        clear_demo_data(session)  # real data arrived: demo data would only get in the way
    if ok:
        window = clock.today() - timedelta(days=settings.sync_history_days)
        detect_internal_transfers(session, since=window)
        record_snapshot(session, clock.today())
    if results and len(ok) == len(results) and session.get(AppMeta, FULL_RESYNC_KEY) is None:
        session.add(AppMeta(key=FULL_RESYNC_KEY, value=datetime.now(UTC).isoformat()))

    run.items_synced = len(ok)
    run.new_transactions = sum(r.new_transactions for r in results)
    errors = [f"{r.item_id[:8]}…: {r.error}" for r in results if r.error]
    run.error = "; ".join(errors) or None
    if not results or not ok:
        run.status = SyncStatus.ERROR
    elif errors:
        run.status = SyncStatus.PARTIAL
    else:
        run.status = SyncStatus.SUCCESS
    run.finished_at = datetime.now(UTC)
    session.commit()
    log.info(
        "Sync %s: %s items, %s new transactions", run.status, run.items_synced, run.new_transactions
    )
    message = f"{run.new_transactions} transações novas em {run.items_synced} conexões"
    return SyncResult(run.id, run.status, message, results)


def _fail(session: Session, run: SyncRun, error: str) -> SyncResult:
    session.rollback()
    run.status = SyncStatus.ERROR
    run.error = error
    run.finished_at = datetime.now(UTC)
    session.add(run)
    session.commit()
    return SyncResult(run.id, run.status, error)


def make_client(settings: Settings) -> PluggyClient:
    return PluggyClient(
        settings.pluggy_client_id,
        settings.pluggy_client_secret.get_secret_value(),
        settings.pluggy_base_url,
    )
