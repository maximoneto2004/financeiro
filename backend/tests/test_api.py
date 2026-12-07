from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules import all_modules
from app.modules.finance.defaults import (
    CARD_BILL_PAYMENT,
    INTERNAL_TRANSFER,
    ensure_default_categories,
)
from app.modules.finance.models import (
    Account,
    AccountType,
    Category,
    OwnerType,
    Source,
    Transaction,
)


def _setup(session: Session) -> None:
    ensure_default_categories(session)
    cat = {c.name: c.id for c in session.scalars(select(Category))}
    pf = Account(
        external_id="a-pf",
        institution="Banco X",
        name="PF",
        type=AccountType.CHECKING,
        owner_type=OwnerType.PF,
        source=Source.MANUAL,
    )
    pj = Account(
        external_id="a-pj",
        institution="Banco X",
        name="PJ",
        type=AccountType.CHECKING,
        owner_type=OwnerType.PJ,
        source=Source.MANUAL,
    )
    card = Account(
        external_id="a-card",
        institution="Banco X",
        name="Card",
        type=AccountType.CREDIT_CARD,
        owner_type=OwnerType.PF,
        source=Source.MANUAL,
    )
    session.add_all([pf, pj, card])
    session.flush()
    rows = [
        (pj, 1_000_00, "Client", cat["Clientes PJ"], False),
        (pj, -500_00, "To PF", cat[INTERNAL_TRANSFER], True),
        (pf, 500_00, "From PJ", cat[INTERNAL_TRANSFER], True),
        (card, -120_00, "iFood", cat["Delivery"], False),
        (card, -80_00, "Market", cat["Mercado"], False),
        (pf, -200_00, "Card bill", cat[CARD_BILL_PAYMENT], False),
        (pf, -30_00, "Unknown", None, False),
    ]
    for i, (acc, cents, desc, cat_id, internal) in enumerate(rows):
        session.add(
            Transaction(
                external_id=f"t{i}",
                account_id=acc.id,
                date=date(2026, 11, 10 + i),
                amount_cents=cents,
                description=desc,
                category_id=cat_id,
                source=Source.MANUAL,
                is_internal_transfer=internal,
            )
        )
    session.commit()


def test_health_lists_modules(client: TestClient) -> None:
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert [m["key"] for m in body["modules"]] == [m.key for m in all_modules()]
    assert {"finance", "habits"} <= {m["key"] for m in body["modules"]}


def test_finance_info(client: TestClient) -> None:
    assert client.get("/api/finance/info").json()["demo_data"] is False


def test_summary_excludes_internal_transfers_and_card_bill(
    client: TestClient, session: Session
) -> None:
    _setup(session)
    all_ = client.get("/api/finance/summary/month", params={"month": "2026-11"}).json()
    assert all_["income_cents"] == 1_000_00
    assert all_["expense_cents"] == 120_00 + 80_00 + 30_00

    pf = client.get("/api/finance/summary/month", params={"month": "2026-11", "owner": "PF"}).json()
    assert pf["income_cents"] == 0
    assert pf["expense_cents"] == 230_00

    pj = client.get("/api/finance/summary/month", params={"month": "2026-11", "owner": "PJ"}).json()
    assert pj["income_cents"] == 1_000_00
    assert pj["expense_cents"] == 0


def test_transactions_owner_filter(client: TestClient, session: Session) -> None:
    _setup(session)
    assert client.get("/api/finance/transactions").json()["total"] == 7
    pj = client.get("/api/finance/transactions", params={"owner": "PJ"}).json()["items"]
    assert {t["description"] for t in pj} == {"Client", "To PF"}
    assert len(client.get("/api/finance/accounts", params={"owner": "PF"}).json()) == 2


def test_invalid_month(client: TestClient) -> None:
    assert client.get("/api/finance/summary/month", params={"month": "2026-13"}).status_code == 422
