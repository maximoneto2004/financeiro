from collections.abc import Iterator
from datetime import date

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import clock
from app.config import Settings
from app.modules.finance.defaults import (
    CARD_BILL_PAYMENT,
    INTERNAL_TRANSFER,
    UNCATEGORIZED,
    category_paths,
    ensure_default_categories,
    ensure_default_rules,
)
from app.modules.finance.demo import has_demo_data, seed_demo_data
from app.modules.finance.models import (
    Account,
    AccountType,
    CategorySource,
    OwnerType,
    PluggyItemState,
    Source,
    SyncRun,
    SyncStatus,
    Transaction,
    TransactionStatus,
)
from app.modules.finance.pluggy.schemas import PluggyAccount
from app.modules.finance.sync import item_institution, run_sync
from tests.pluggy_fake import ITEM_ID, FakePluggy, load


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        pluggy_client_id="client-id",
        pluggy_client_secret="client-secret",
        pluggy_item_ids=ITEM_ID,
        scheduler_enabled=False,
    )


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(clock, "today", lambda: date(2026, 12, 7))
    yield


@pytest.fixture
def db(session: Session) -> Session:
    ensure_default_categories(session)
    ensure_default_rules(session)
    session.commit()
    return session


def _tx(session: Session, external_id: str) -> Transaction:
    tx = session.scalar(select(Transaction).where(Transaction.external_id == external_id))
    assert tx is not None
    return tx


def test_full_sync_maps_accounts_signs_and_categories(db: Session, settings: Settings) -> None:
    fake = FakePluggy()
    result = run_sync(db, fake.client(), settings)
    assert result.status == SyncStatus.SUCCESS
    assert db.scalar(select(func.count()).select_from(Transaction)) == 10

    accounts = {a.external_id: a for a in db.scalars(select(Account))}
    assert accounts["acc-card-pf"].type == AccountType.CREDIT_CARD
    assert accounts["acc-card-pf"].balance_cents == -83010
    assert accounts["acc-checking-pf"].owner_type == OwnerType.PF
    assert accounts["acc-checking-pj"].owner_type == OwnerType.PJ
    assert accounts["acc-checking-pf"].balance_cents == 152035
    assert accounts["acc-checking-pf"].institution == "Banco Exemplo"

    paths = category_paths(db)
    # Card charges come positive from Pluggy with type DEBIT: stored as outflows.
    ifood = _tx(db, "tx-1001")
    assert ifood.amount_cents == -5890
    assert ifood.category_id == paths["Alimentação/Delivery"]
    assert ifood.category_source == CategorySource.RULE
    claude = _tx(db, "tx-1002")
    assert claude.category_id == paths["Assinaturas/IA"]
    assert _tx(db, "tx-1003").category_id == paths["Alimentação/Mercado"]
    assert _tx(db, "tx-1003").category_source == CategorySource.PROVIDER
    assert _tx(db, "tx-1004").amount_cents == 65040
    assert _tx(db, "tx-1004").category_id == paths[CARD_BILL_PAYMENT]
    assert _tx(db, "tx-0003").category_id == paths[CARD_BILL_PAYMENT]
    assert _tx(db, "tx-0004").category_id == paths[UNCATEGORIZED]
    assert _tx(db, "tx-0004").status == TransactionStatus.PENDING
    pix = _tx(db, "tx-0001")
    assert pix.category_id == paths[INTERNAL_TRANSFER]
    assert pix.is_internal_transfer

    state = db.scalar(select(PluggyItemState))
    assert state is not None and state.status == "UPDATED"


def test_resync_never_duplicates_and_keeps_user_category(db: Session, settings: Settings) -> None:
    fake = FakePluggy()
    run_sync(db, fake.client(), settings)
    paths = category_paths(db)
    tx = _tx(db, "tx-0004")
    tx.category_id = paths["Compras"]
    tx.category_source = CategorySource.USER
    db.commit()

    result = run_sync(db, fake.client(), settings, force=True)
    assert result.status == SyncStatus.SUCCESS
    assert result.items[0].new_transactions == 0
    assert db.scalar(select(func.count()).select_from(Transaction)) == 10
    assert _tx(db, "tx-0004").category_id == paths["Compras"]


def test_manual_sync_is_skipped_without_new_data(db: Session, settings: Settings) -> None:
    fake = FakePluggy()
    run_sync(db, fake.client(), settings)
    fake.item["lastUpdatedAt"] = "2026-12-01T09:00:00.000Z"  # older than our last sync
    result = run_sync(db, fake.client(), settings)
    assert result.status == SyncStatus.SKIPPED
    assert result.run_id is None
    assert db.scalar(select(func.count()).select_from(SyncRun)) == 1  # no-op runs are not kept


def test_pending_replaced_by_new_id_is_removed(db: Session, settings: Settings) -> None:
    fake = FakePluggy()
    run_sync(db, fake.client(), settings)
    page2 = fake.transactions["acc-checking-pf"][1]
    page2["results"][1]["id"] = "tx-0004-posted"
    page2["results"][1]["status"] = "POSTED"
    page2["results"][1]["providerId"] = "prov-4b"
    run_sync(db, fake.client(), settings, force=True)
    ids = set(db.scalars(select(Transaction.external_id)))
    assert "tx-0004" not in ids
    assert "tx-0004-posted" in ids


def test_reauthorized_item_reconciles_by_provider_id(db: Session, settings: Settings) -> None:
    fake = FakePluggy()
    run_sync(db, fake.client(), settings)
    for page in fake.transactions["acc-checking-pf"]:
        for t in page["results"]:
            t["id"] = t["id"] + "-new"
    run_sync(db, fake.client(), settings, force=True)
    assert db.scalar(select(func.count()).select_from(Transaction)) == 10
    assert _tx(db, "tx-0002-new").amount_cents == -180000


def test_expired_authorization_is_recorded(db: Session, settings: Settings) -> None:
    fake = FakePluggy()
    fake.item = load("item_expired.json")
    result = run_sync(db, fake.client(), settings)
    assert result.status == SyncStatus.ERROR
    assert result.items[0].expired
    state = db.scalar(select(PluggyItemState))
    assert state is not None and state.error_code == "USER_AUTHORIZATION_EXPIRED"
    assert "/accounts" not in fake.calls


def test_real_data_replaces_demo_data(db: Session, settings: Settings) -> None:
    seed_demo_data(db, today=date(2026, 12, 7))
    db.commit()
    run_sync(db, FakePluggy().client(), settings)
    assert not has_demo_data(db)
    runs = db.scalars(select(SyncRun)).all()
    assert [r.status for r in runs] == [SyncStatus.SUCCESS]


def test_owner_locked_account_is_not_overwritten(db: Session, settings: Settings) -> None:
    fake = FakePluggy()
    run_sync(db, fake.client(), settings)
    acc = db.scalar(select(Account).where(Account.external_id == "acc-checking-pf"))
    assert acc is not None
    acc.owner_type = OwnerType.PJ
    acc.owner_locked = True
    db.commit()
    run_sync(db, fake.client(), settings, force=True)
    db.refresh(acc)
    assert acc.owner_type == OwnerType.PJ


def test_item_endpoint_404_falls_back_to_accounts(db: Session, settings: Settings) -> None:
    fake = FakePluggy()
    fake.item_missing = True
    result = run_sync(db, fake.client(), settings)
    assert result.status == SyncStatus.SUCCESS
    assert db.scalar(select(func.count()).select_from(Transaction)) == 10
    state = db.scalar(select(PluggyItemState))
    assert state is not None and state.last_error is None and state.last_synced_at is not None


def test_unknown_item_reports_clear_error(db: Session, settings: Settings) -> None:
    fake = FakePluggy()
    fake.item_missing = True
    fake.accounts_missing = True
    result = run_sync(db, fake.client(), settings)
    assert result.status == SyncStatus.ERROR
    state = db.scalar(select(PluggyItemState))
    assert state is not None and state.last_error is not None
    assert "Connected Items" in state.last_error


def test_item_institution_names_cards_by_their_bank() -> None:
    bank = PluggyAccount(id="a", type="BANK", name="Conta Banco Inter", marketingName=None)
    card = PluggyAccount(id="b", type="CREDIT", name="GOLD", marketingName="GOLD")
    assert item_institution([card, bank], "MeuPluggy") == "Banco Inter"
    assert item_institution([card], "Nubank") == "Nubank"
    assert item_institution([card], None) == "GOLD"


def test_sync_run_times_are_utc_aware(db: Session, settings: Settings) -> None:
    run_sync(db, FakePluggy().client(), settings)
    db.expire_all()
    run = db.scalars(select(SyncRun)).one()
    assert run.started_at.tzinfo is not None


def _card_row(tx_id: str, status: str, number: int | None) -> dict[str, object]:
    row: dict[str, object] = {
        "id": tx_id,
        "accountId": "acc-card-pf",
        "date": "2026-09-12T00:00:00.000Z",
        "description": "LOJA EXEMPLO 3X",
        "amount": 100.0,
        "type": "DEBIT",
        "status": status,
    }
    if number is not None:
        row["creditCardMetadata"] = {"installmentNumber": number, "totalInstallments": 3}
    return row


def test_installments_on_purchase_date_are_spread_by_month(db: Session, settings: Settings) -> None:
    fake = FakePluggy()
    fake.transactions["acc-card-pf"][0]["results"] += [
        _card_row("inst-1", "POSTED", 1),
        _card_row("inst-2", "PENDING", 2),
        _card_row("inst-3", "PENDING", 3),
    ]
    run_sync(db, fake.client(), settings)
    dates = {t.external_id: t.date for t in db.scalars(select(Transaction))}
    assert dates["inst-1"] == date(2026, 9, 12)
    assert dates["inst-2"] == date(2026, 10, 12)
    assert dates["inst-3"] == date(2026, 11, 12)
    inst = _tx(db, "inst-3")
    assert inst.installment_number == 3 and inst.provider_date == date(2026, 9, 12)


def test_identical_pending_card_rows_without_metadata_are_spread() -> None:
    from app.modules.finance.pluggy.schemas import PluggyTransaction
    from app.modules.finance.sync import installment_dates

    rows = [
        PluggyTransaction.model_validate(_card_row(i, s, None))
        for i, s in (("b", "PENDING"), ("a", "POSTED"), ("c", "PENDING"))
    ]
    assert installment_dates(rows, is_card=True) == {
        "b": date(2026, 10, 12),
        "c": date(2026, 11, 12),
    }
    assert installment_dates(rows, is_card=False) == {}
    posted_pair = [PluggyTransaction.model_validate(_card_row(i, "POSTED", None)) for i in "xy"]
    assert installment_dates(posted_pair, is_card=True) == {}  # could be two real purchases


def test_add_months_clamps_day() -> None:
    from app.modules.finance.sync import add_months

    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2026, 11, 15), 3) == date(2027, 2, 15)


def test_installments_grouped_by_purchase_not_amount() -> None:
    from app.modules.finance.pluggy.schemas import PluggyTransaction
    from app.modules.finance.sync import installment_dates

    def row(n: int, amount: float, day: str = "2026-05-10") -> PluggyTransaction:
        return PluggyTransaction.model_validate(
            {
                "id": f"v{n}",
                "date": f"{day}T00:00:00.000Z",
                "description": "APP EXEMPLO",
                "amount": amount,
                "type": "DEBIT",
                "status": "POSTED" if n == 1 else "PENDING",
                "creditCardMetadata": {"installmentNumber": n, "totalInstallments": 6},
            }
        )

    rows = [row(n, 33.33) for n in range(1, 6)] + [row(6, 33.35)]  # last one has the cents
    dates = installment_dates(rows, is_card=True)
    assert dates["v2"] == date(2026, 6, 10) and dates["v6"] == date(2026, 10, 10)
    assert "v1" not in dates
    # A bank that already dates each installment by its bill is left alone.
    billed = [row(n, 33.33, f"2026-0{n + 4}-10") for n in range(1, 4)]
    assert installment_dates(billed, is_card=True) == {}


def test_past_installments_are_not_pending(
    db: Session, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app import clock

    monkeypatch.setattr(clock, "today", lambda: date(2026, 10, 20))
    fake = FakePluggy()
    fake.transactions["acc-card-pf"][0]["results"] += [
        _card_row("inst-1", "POSTED", 1),
        _card_row("inst-2", "PENDING", 2),
        _card_row("inst-3", "PENDING", 3),
    ]
    run_sync(db, fake.client(), settings)
    assert _tx(db, "inst-2").status == TransactionStatus.POSTED  # 2026-10-12, already billed
    assert _tx(db, "inst-3").status == TransactionStatus.PENDING  # 2026-11-12


def test_bill_payment_labelled_as_transfer_is_not_spending(db: Session, settings: Settings) -> None:
    fake = FakePluggy()
    fake.transactions["acc-checking-pf"][0]["results"].append(
        {
            "id": "bill-pay",
            "accountId": "acc-checking-pf",
            "description": "Pagamento efetuado - Pagamento Fatura",
            "descriptionRaw": None,
            "amount": 812.4,
            "type": "DEBIT",
            "date": "2026-12-05T10:00:00.000Z",
            "category": "Transfers",
            "categoryId": "05000000",
            "status": "POSTED",
        }
    )
    run_sync(db, fake.client(), settings)
    paths = category_paths(db)
    assert _tx(db, "bill-pay").category_id == paths[CARD_BILL_PAYMENT]


def test_bill_payment_detection_text() -> None:
    from app.modules.finance.categorize import is_bill_payment

    assert is_bill_payment("Pagamento efetuado - Pagamento Fatura", is_card=False)
    assert is_bill_payment("PAGTO FATURA CARTAO", is_card=False)
    assert not is_bill_payment("Pagamento efetuado - Boleto Enel", is_card=False)
    assert not is_bill_payment("Pix enviado Fulano", is_card=False)
    assert is_bill_payment("Pagamento recebido", is_card=True, amount_cents=81240)
    assert not is_bill_payment("Pagamento recebido", is_card=True, amount_cents=-100)
    assert not is_bill_payment("Pagamento recebido", is_card=False, amount_cents=81240)


def test_category_fix_runs_once(db: Session) -> None:
    from app.modules.finance.rules import apply_category_fixes

    acc = Account(
        external_id="acc-x",
        institution="Banco",
        name="Conta",
        type=AccountType.CHECKING,
        owner_type=OwnerType.PF,
        source=Source.PLUGGY,
    )
    db.add(acc)
    db.flush()
    paths = category_paths(db)
    db.add(
        Transaction(
            external_id="old-bill",
            account_id=acc.id,
            date=date(2026, 11, 5),
            amount_cents=-81240,
            description="Pagamento efetuado - Pagamento Fatura",
            raw_description="Pagamento efetuado - Pagamento Fatura",
            provider_category="Transfers",
            category_id=paths["Pix e transferências"],
            category_source=CategorySource.PROVIDER,
            source=Source.PLUGGY,
        )
    )
    db.flush()
    assert apply_category_fixes(db) == 1
    assert _tx(db, "old-bill").category_id == paths[CARD_BILL_PAYMENT]
    assert apply_category_fixes(db) == 0


def test_bill_payment_wrongly_paired_is_unpaired(db: Session) -> None:
    from app.modules.finance.models import InternalStatus
    from app.modules.finance.rules import apply_category_fixes
    from app.modules.finance.transfers import detect_internal_transfers

    accounts = []
    for n in range(2):
        acc = Account(
            external_id=f"acc-{n}",
            institution="Banco",
            name=f"Conta {n}",
            type=AccountType.CHECKING,
            owner_type=OwnerType.PF,
            source=Source.PLUGGY,
        )
        db.add(acc)
        accounts.append(acc)
    db.flush()
    paths = category_paths(db)
    for ext, acc, cents, desc in (
        ("bill", accounts[0], -50000, "Pagamento efetuado - Pagamento Fatura"),
        ("income", accounts[1], 50000, "Pix recebido Cliente"),
    ):
        db.add(
            Transaction(
                external_id=ext,
                account_id=acc.id,
                date=date(2026, 8, 11),
                amount_cents=cents,
                description=desc,
                raw_description=desc,
                provider_category="Transfers",
                category_id=paths["Pix e transferências"],
                category_source=CategorySource.PROVIDER,
                source=Source.PLUGGY,
            )
        )
    db.flush()
    assert detect_internal_transfers(db) == 1  # the old, wrong pairing
    assert _tx(db, "bill").internal_status == InternalStatus.AUTO
    apply_category_fixes(db)
    bill, income = _tx(db, "bill"), _tx(db, "income")
    assert bill.category_id == paths[CARD_BILL_PAYMENT] and not bill.is_internal_transfer
    assert not income.is_internal_transfer and income.transfer_pair_id is None
    assert detect_internal_transfers(db) == 0  # bill payments are never paired again


def test_pix_to_ifood_is_delivery(db: Session) -> None:
    from app.modules.finance.categorize import Categorizer

    match = Categorizer(db).categorize(
        "PIX ENVIADO IFOOD.COM AGENCIA DE RESTAURANTES ONLINE S.A.", None, "Transfers"
    )
    assert match.category_id == category_paths(db)["Alimentação/Delivery"]


# -- foreign currencies -----------------------------------------------------------------------


def test_international_card_charge_uses_amount_in_account_currency(
    db: Session, settings: Settings
) -> None:
    fake = FakePluggy()
    row = _card_row("usd-1", "POSTED", None)
    row.update(
        {
            "description": "AI SERVICE",
            "amount": 15.0,
            "amountInAccountCurrency": 89.54,
            "currencyCode": "USD",
        }
    )
    fake.transactions["acc-card-pf"][0]["results"].append(row)
    run_sync(db, fake.client(), settings)
    tx = _tx(db, "usd-1")
    assert tx.amount_cents == -8954  # what the bank charged in reais
    assert tx.currency == "USD" and tx.original_amount_cents == -1500
    plain = db.scalar(
        select(Transaction).where(
            Transaction.currency == "BRL", Transaction.source == Source.PLUGGY
        )
    )
    assert plain is not None and plain.original_amount_cents is None


def _usd_account(fake: FakePluggy) -> None:
    fake.accounts["results"].append(
        {
            "id": "acc-wise-usd",
            "itemId": ITEM_ID,
            "type": "BANK",
            "subtype": "CHECKING_ACCOUNT",
            "number": "WISE-1",
            "name": "USD balance",
            "balance": 100.0,
            "currencyCode": "USD",
            "taxNumber": "000.000.000-00",
        }
    )
    fake.transactions["acc-wise-usd"] = [
        {
            "results": [
                {
                    "id": "wise-in",
                    "accountId": "acc-wise-usd",
                    "date": "2026-12-05T10:00:00.000Z",  # Saturday: Friday's PTAX applies
                    "description": "Payment received",
                    "amount": 1000.0,
                    "currencyCode": "USD",
                    "type": "CREDIT",
                },
                {
                    "id": "wise-out",
                    "accountId": "acc-wise-usd",
                    "date": "2026-12-01T10:00:00.000Z",
                    "description": "Card purchase",
                    "amount": 20.0,
                    "currencyCode": "EUR",
                    "amountInAccountCurrency": 21.5,
                    "type": "DEBIT",
                },
            ]
        }
    ]


def test_usd_account_is_converted_by_ptax(
    db: Session, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    from decimal import Decimal

    from app.modules.finance import fx

    quotes = [(date(2026, 12, 1), Decimal("5.40")), (date(2026, 12, 4), Decimal("5.50"))]
    monkeypatch.setattr(fx, "fetch_ptax_currency", lambda cur, start, end, http=None: quotes)
    fake = FakePluggy()
    _usd_account(fake)
    result = run_sync(db, fake.client(), settings)
    assert result.status == SyncStatus.SUCCESS

    account = db.scalar(select(Account).where(Account.external_id == "acc-wise-usd"))
    assert account is not None and account.currency == "USD"
    assert account.balance_original_cents == 10000
    assert account.balance_cents == 55000  # US$ 100 at the latest PTAX (5.50), never R$ 100

    received = _tx(db, "wise-in")
    assert received.currency == "USD" and received.original_amount_cents == 100000
    assert received.amount_cents == 550000
    spent = _tx(db, "wise-out")  # EUR purchase: the account's USD figure is converted
    assert spent.original_amount_cents == -2150 and spent.amount_cents == -11610


def test_usd_account_without_any_quote_fails_only_that_item(
    db: Session, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    import httpx

    from app.modules.finance import fx

    def offline(*_: object, **__: object) -> list[object]:
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(fx, "fetch_ptax_currency", offline)
    fake = FakePluggy()
    _usd_account(fake)
    result = run_sync(db, fake.client(), settings)
    assert result.status == SyncStatus.ERROR
    assert "cotação USD/BRL" in (result.items[0].error or "")
    assert db.scalar(select(Transaction).where(Transaction.currency == "USD")) is None


def test_rate_book_uses_cached_quotes_offline(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    from decimal import Decimal

    import httpx

    from app.modules.finance import fx

    monkeypatch.setattr(
        fx,
        "fetch_ptax_currency",
        lambda *a, **k: [(date(2026, 12, 3), Decimal("5.45"))],
    )
    fx.RateBook(db).load("USD", date(2026, 12, 1))

    def offline(*_: object, **__: object) -> list[object]:
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(fx, "fetch_ptax_currency", offline)
    book = fx.RateBook(db)
    book.load("USD", date(2026, 12, 1))
    assert book.rate("USD", date(2026, 12, 7)) == Decimal("5.45")
