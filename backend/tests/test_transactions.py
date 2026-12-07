from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.finance.defaults import (
    INTERNAL_TRANSFER,
    category_paths,
    ensure_default_categories,
)
from app.modules.finance.models import (
    Account,
    AccountType,
    CategorySource,
    InternalStatus,
    OwnerType,
    Source,
    Transaction,
)
from app.modules.finance.rules import suggest_pattern
from app.modules.finance.transfers import detect_internal_transfers


@pytest.fixture
def data(session: Session) -> dict[str, int]:
    ensure_default_categories(session)
    paths = category_paths(session)

    def acc(key: str, owner: OwnerType, kind: AccountType = AccountType.CHECKING) -> Account:
        a = Account(
            external_id=key,
            institution="Banco X",
            name=key,
            type=kind,
            owner_type=owner,
            source=Source.MANUAL,
        )
        session.add(a)
        session.flush()
        return a

    pf, pj, picpay = acc("pf", OwnerType.PF), acc("pj", OwnerType.PJ), acc("picpay", OwnerType.PF)
    card = acc("card", OwnerType.PF, AccountType.CREDIT_CARD)
    rows = [
        ("t1", pj, date(2026, 11, 5), 1_000_000, "Pix recebido Cliente Exemplo"),
        ("t2", pj, date(2026, 11, 6), -300_000, "Pix enviado conta PF"),
        ("t3", pf, date(2026, 11, 7), 300_000, "Pix recebido conta PJ"),
        ("t4", pf, date(2026, 11, 9), -5_000, "Pix enviado PicPay"),
        ("t5", picpay, date(2026, 11, 9), 5_000, "Pix recebido Inter"),
        ("t6", card, date(2026, 11, 10), -4_590, "PADARIA DO BAIRRO 1234"),
        ("t7", card, date(2026, 11, 20), -3_200, "PADARIA DO BAIRRO 9876"),
        ("t8", pf, date(2026, 11, 25), -5_000, "Pix enviado Amigo"),
    ]
    ids = {}
    for key, account, day, cents, desc in rows:
        tx = Transaction(
            external_id=key,
            account_id=account.id,
            date=day,
            amount_cents=cents,
            description=desc,
            raw_description=desc.upper(),
            category_id=paths["A categorizar"],
            source=Source.MANUAL,
        )
        session.add(tx)
        session.flush()
        ids[key] = tx.id
    session.commit()
    ids.update({f"cat:{k}": v for k, v in paths.items()})
    return ids


def test_detects_transfers_between_own_accounts(session: Session, data: dict[str, int]) -> None:
    assert detect_internal_transfers(session) == 2
    internal = {
        t.external_id for t in session.scalars(select(Transaction)) if t.is_internal_transfer
    }
    assert internal == {"t2", "t3", "t4", "t5"}
    t2 = session.get(Transaction, data["t2"])
    assert t2 is not None and t2.internal_status == InternalStatus.AUTO
    assert t2.transfer_pair_id == data["t3"]
    assert t2.category_id == data[f"cat:{INTERNAL_TRANSFER}"]
    assert detect_internal_transfers(session) == 0  # idempotent


def test_review_confirm_and_undo(
    client: TestClient, session: Session, data: dict[str, int]
) -> None:
    detect_internal_transfers(session)
    session.commit()
    pairs = client.get("/api/finance/transfers/review").json()
    assert len(pairs) == 2

    client.patch(f"/api/finance/transactions/{data['t2']}", json={"is_internal_transfer": True})
    undo = client.patch(
        f"/api/finance/transactions/{data['t4']}", json={"is_internal_transfer": False}
    )
    assert undo.json()["transaction"]["internal_status"] == "rejected"
    assert client.get("/api/finance/transfers/review").json() == []

    session.expire_all()
    t5 = session.get(Transaction, data["t5"])
    assert t5 is not None and not t5.is_internal_transfer
    # The transfer category is dropped, otherwise it would still be left out of the totals.
    assert t5.category_id == data["cat:A categorizar"]
    # Undone pairs are not detected again.
    assert detect_internal_transfers(session) == 0


def test_filters_and_totals(client: TestClient, session: Session, data: dict[str, int]) -> None:
    detect_internal_transfers(session)
    session.commit()
    url = "/api/finance/transactions"
    everything = client.get(url).json()
    assert everything["total"] == 8
    assert everything["income_cents"] == 1_000_000
    assert everything["expense_cents"] == 4_590 + 3_200 + 5_000

    assert client.get(url, params={"search": "padaria"}).json()["total"] == 2
    assert client.get(url, params={"internal": "exclude"}).json()["total"] == 4
    assert client.get(url, params={"internal": "review"}).json()["total"] == 4
    assert client.get(url, params={"owner": "PJ"}).json()["total"] == 2
    assert client.get(url, params={"direction": "in"}).json()["total"] == 3
    nov = {"date_from": "2026-11-09", "date_to": "2026-11-10"}
    assert client.get(url, params=nov).json()["total"] == 3
    assert client.get(url, params={"uncategorized": True}).json()["total"] == 4
    food = data["cat:Alimentação"]
    assert client.get(url, params={"category_id": food}).json()["total"] == 0


def test_category_edit_suggests_rule_and_rule_applies(
    client: TestClient, session: Session, data: dict[str, int]
) -> None:
    bakery = data["cat:Alimentação/Restaurantes"]
    response = client.patch(
        f"/api/finance/transactions/{data['t6']}", json={"category_id": bakery, "notes": " café "}
    ).json()
    assert response["transaction"]["category_source"] == "user"
    assert response["transaction"]["notes"] == "café"
    suggestion = response["rule_suggestion"]
    assert suggestion == {"pattern": "PADARIA DO BAIRRO", "category_id": bakery, "matches": 1}

    created = client.post(
        "/api/finance/rules",
        json={"pattern": suggestion["pattern"], "category_id": bakery},
    ).json()
    assert created["applied"] == 1
    session.expire_all()
    t7 = session.get(Transaction, data["t7"])
    assert t7 is not None and t7.category_id == bakery
    assert t7.category_source == CategorySource.RULE


def test_bulk_category(client: TestClient, session: Session, data: dict[str, int]) -> None:
    target = data["cat:Compras"]
    body = {"ids": [data["t6"], data["t7"]], "category_id": target}
    assert client.post("/api/finance/transactions/bulk-category", json=body).json() == {
        "updated": 2
    }


def test_invalid_regex_rule_is_rejected(client: TestClient, data: dict[str, int]) -> None:
    body = {"pattern": "(", "is_regex": True, "category_id": data["cat:Compras"]}
    assert client.post("/api/finance/rules", json=body).status_code == 422


def test_suggest_pattern() -> None:
    assert suggest_pattern("PIX ENVIADO 12/11 JOAO SILVA 123") == "JOAO SILVA"
    assert suggest_pattern("IFD*IFOOD SAO PAULO") == "IFD IFOOD SAO PAULO"


def test_confirm_all(client: TestClient, session: Session, data: dict[str, int]) -> None:
    detect_internal_transfers(session)
    session.commit()
    assert client.post("/api/finance/transfers/confirm-all").json() == {"confirmed": 4}
    assert client.get("/api/finance/transfers/review").json() == []


def test_bank_flagged_transfer_without_pair_is_reviewed(
    client: TestClient, session: Session, data: dict[str, int]
) -> None:
    t8 = session.get(Transaction, data["t8"])
    assert t8 is not None
    t8.category_id = data[f"cat:{INTERNAL_TRANSFER}"]
    t8.category_source = CategorySource.PROVIDER
    t8.is_internal_transfer = True
    t8.internal_status = InternalStatus.AUTO
    session.commit()

    review = client.get("/api/finance/transfers/review").json()
    assert len(review) == 1
    assert review[0]["outflow"]["id"] == data["t8"] and review[0]["inflow"] is None
    assert client.post("/api/finance/transfers/confirm-all").json() == {"confirmed": 1}
