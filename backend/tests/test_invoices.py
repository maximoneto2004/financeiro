"""Weekly invoices for Wise receipts, with fictitious data."""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import clock
from app.modules.finance import fx
from app.modules.finance.defaults import ensure_default_categories
from app.modules.finance.invoices import payer_key, payer_name, refresh_tasks
from app.modules.finance.models import (
    Account,
    AccountType,
    OwnerType,
    Source,
    Transaction,
    TransactionStatus,
)

URL = "/api/finance/invoices"


@pytest.fixture(autouse=True)
def fixed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clock, "today", lambda: date(2026, 12, 22))  # a Tuesday


@pytest.fixture
def accounts(session: Session) -> tuple[Account, Account]:
    ensure_default_categories(session)
    wise, inter = (
        Account(
            external_id=ext,
            institution=ext,
            name=ext,
            type=AccountType.CHECKING,
            owner_type=OwnerType.PJ,
            source=source,
            currency=currency,
        )
        for ext, source, currency in (
            ("wise-2-USD", Source.WISE_API, "USD"),
            ("inter", Source.PLUGGY, "BRL"),
        )
    )
    session.add_all([wise, inter])
    session.commit()
    return wise, inter


def _tx(session: Session, account: Account, ident: str, day: date, usd: int, **extra: Any) -> int:
    tx = Transaction(
        external_id=ident,
        account_id=account.id,
        date=day,
        amount_cents=usd * 5,
        currency="USD",
        original_amount_cents=usd,
        description="Example Client LLC",
        source=account.source,
        **extra,
    )
    session.add(tx)
    session.flush()
    refresh_tasks(session)
    session.commit()
    return tx.id


def _tasks(client: TestClient, status: str = "open") -> list[dict[str, Any]]:
    data: list[dict[str, Any]] = client.get(f"/api/tasks?status={status}").json()
    return data


def test_only_wise_receipts_grouped_monday_to_sunday(
    client: TestClient, session: Session, accounts: tuple[Account, Account]
) -> None:
    wise, inter = accounts
    _tx(session, wise, "old", date(2026, 12, 20), 100)  # Sunday of the previous week
    _tx(session, wise, "mon", date(2026, 12, 21), 1000)
    _tx(session, wise, "sun", date(2026, 12, 27), 2000)
    _tx(session, wise, "next", date(2026, 12, 28), 3000)
    _tx(session, wise, "out", date(2026, 12, 22), -500)
    _tx(session, wise, "conversion", date(2026, 12, 22), 700, is_internal_transfer=True)
    _tx(session, wise, "pending", date(2026, 12, 22), 800, status=TransactionStatus.PENDING)
    _tx(session, inter, "pix", date(2026, 12, 22), 900)

    data = client.get(URL).json()
    assert data["tracking_start"] == "2026-12-21"  # control starts on the week of first use
    assert [(w["start"], w["end"], w["total_cents"]) for w in data["weeks"]] == [
        ("2026-12-28", "2027-01-03", 15000),
        ("2026-12-21", "2026-12-27", 15000),
    ]
    assert [r["original_amount_cents"] for r in data["weeks"][1]["receipts"]] == [1000, 2000]
    assert [t["due_date"] for t in _tasks(client)] == ["2026-12-28", "2027-01-04"]

    # Any day of an older week brings that whole week in; going forward removes it again.
    data = client.put(f"{URL}/start", json={"start": "2026-12-16"}).json()
    assert data["tracking_start"] == "2026-12-14" and len(data["weeks"]) == 3
    assert _tasks(client)[0]["overdue"]
    client.put(f"{URL}/start", json={"start": "2026-12-22"})
    assert len(_tasks(client)) == 2


def test_task_and_page_stay_in_step(
    client: TestClient, session: Session, accounts: tuple[Account, Account]
) -> None:
    wise, _ = accounts
    _tx(session, wise, "a", date(2026, 12, 21), 1000)
    (task,) = _tasks(client)
    assert task["title"] == "Enviar notas ao contador (21/12 a 27/12)"
    assert task["link"] == "financas/notas"

    # Ticking the task marks the week, and reopening it undoes only the sending.
    client.post(f"/api/tasks/{task['id']}/done", json={"done": True})
    (week,) = client.get(URL).json()["weeks"]
    assert week["issued"] and week["sent_at"]
    client.post(f"/api/tasks/{task['id']}/done", json={"done": False})
    (week,) = client.get(URL).json()["weeks"]
    assert week["issued"] and week["sent_at"] is None

    # And the other way around.
    client.put(f"{URL}/weeks/2026-12-21", json={"sent": True})
    assert _tasks(client) == [] and len(_tasks(client, "done")) == 1
    client.put(f"{URL}/weeks/2026-12-21", json={"issued": False})
    assert len(_tasks(client)) == 1
    (week,) = client.get(URL).json()["weeks"]
    assert not week["issued"] and week["sent_at"] is None

    # Automatic tasks are not edited or deleted by hand.
    assert client.delete(f"/api/tasks/{task['id']}").status_code == 409
    body = {"title": "Outra coisa"}
    assert client.put(f"/api/tasks/{task['id']}", json=body).status_code == 409
    assert client.put(f"{URL}/weeks/2026-11-02", json={"sent": True}).status_code == 404


def test_late_receipt_reopens_the_week(
    client: TestClient, session: Session, accounts: tuple[Account, Account]
) -> None:
    wise, _ = accounts
    _tx(session, wise, "a", date(2026, 12, 21), 1000)
    client.put(f"{URL}/weeks/2026-12-21", json={"sent": True})
    client.post("/api/tasks/clear-done")
    with_done_cleared = client.put(f"{URL}/start", json={"start": "2026-12-21"}).json()
    assert with_done_cleared["weeks"][0]["sent_at"]
    assert _tasks(client, "all") == []  # clearing the done list does not bring it back

    _tx(session, wise, "b", date(2026, 12, 23), 500)
    (week,) = client.get(URL).json()["weeks"]
    assert week["late_count"] == 1 and week["sent_at"] is None
    assert [r["sent"] for r in week["receipts"]] == [True, False]
    assert len(_tasks(client)) == 1


def test_receipt_without_invoice_and_reclassified_transfer(
    client: TestClient, session: Session, accounts: tuple[Account, Account]
) -> None:
    wise, _ = accounts
    a = _tx(session, wise, "a", date(2026, 12, 21), 1000)
    b = _tx(session, wise, "b", date(2026, 12, 22), 500)
    (week,) = client.put(f"{URL}/receipts/tx-{a}", json={"skipped": True}).json()["weeks"]
    assert week["total_cents"] == 2500 and len(week["receipts"]) == 2
    client.put(f"{URL}/receipts/tx-{b}", json={"skipped": True})
    assert _tasks(client) == []  # nothing left to invoice
    client.put(f"{URL}/receipts/tx-{b}", json={"skipped": False})
    assert len(_tasks(client)) == 1

    # Marking it as a transfer between own accounts on the Transactions page removes it.
    client.patch(f"/api/finance/transactions/{b}", json={"is_internal_transfer": True})
    (week,) = client.get(URL).json()["weeks"]
    assert [r["id"] for r in week["receipts"]] == [f"tx-{a}"]
    assert _tasks(client) == []


def test_receipt_added_by_hand(
    client: TestClient,
    session: Session,
    accounts: tuple[Account, Account],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wise, _ = accounts
    _tx(session, wise, "old", date(2026, 12, 3), 1000)
    assert client.get(URL).json()["weeks"] == []
    body = {
        "date": "2026-12-04",
        "payer": "Example Client",
        "amount_cents": 20000,
        "note": " Banco X ",
    }
    data = client.post(f"{URL}/receipts", json=body).json()
    # It brings its whole week, Wise receipts included, without moving the starting date.
    assert data["tracking_start"] == "2026-12-21"
    (week,) = data["weeks"]
    assert [(r["manual"], r["amount_cents"]) for r in week["receipts"]] == [
        (False, 5000),
        (True, 20000),
    ]
    assert [r["note"] for r in week["receipts"]] == [None, "Banco X"]
    assert len(data["payers"]) == 1  # "Example Client LLC" and "Example Client" are the same
    assert len(_tasks(client)) == 1
    # It is not income.
    assert client.get("/api/finance/transactions?q=Example").json()["total"] == 1

    monkeypatch.setattr(
        fx, "fetch_ptax_currency", lambda *a, **k: [(date(2026, 12, 4), Decimal("5.40"))]
    )
    usd = {**body, "amount_cents": 1000, "currency": "USD", "date": "2026-12-05"}
    (week,) = client.post(f"{URL}/receipts", json=usd).json()["weeks"]
    last = week["receipts"][-1]
    assert (last["amount_cents"], last["original_amount_cents"]) == (5400, 1000)

    client.put(f"{URL}/weeks/2026-11-30", json={"sent": True})
    assert _tasks(client) == []
    manual = [r["id"] for r in week["receipts"] if r["manual"]]
    for ident in manual:
        assert client.delete(f"{URL}/receipts/{ident}").status_code == 200
    assert client.get(URL).json()["weeks"] == []
    tx = next(r["id"] for r in week["receipts"] if not r["manual"])
    assert client.delete(f"{URL}/receipts/{tx}").status_code == 404


def test_payer_details_are_kept_and_checked(
    client: TestClient, session: Session, accounts: tuple[Account, Account]
) -> None:
    wise, _ = accounts
    _tx(session, wise, "a", date(2026, 12, 21), 1000)
    (payer,) = client.get(URL).json()["payers"]
    assert payer["name"] == "Example Client LLC" and "país" in payer["missing"]
    full = {
        "legal_name": "Example Client LLC",
        "country": "Estados Unidos",
        "street": "Example St",
        "number": "100",
        "city": "Springfield",
        "state": "XX",
        "postal_code": "00000",
        "service": "Desenvolvimento de software",
    }
    (payer,) = client.put(f"{URL}/payers/{payer['key']}", json=full).json()["payers"]
    assert payer["missing"] == ["identificação fiscal"]
    (payer,) = client.put(
        f"{URL}/payers/{payer['key']}", json={**full, "no_tax_id": True, "email": " "}
    ).json()["payers"]
    assert payer["missing"] == [] and payer["email"] is None and payer["city"] == "Springfield"
    in_brazil = {**full, "no_tax_id": True, "country": "Brasil"}
    (payer,) = client.put(f"{URL}/payers/{payer['key']}", json=in_brazil).json()["payers"]
    assert payer["missing"] == ["bairro"]


def test_payer_names() -> None:
    assert payer_name("Received - Example Client LLC") == "Example Client LLC"
    assert payer_name("Example Client LLC") == "Example Client LLC"
    assert payer_key("Example Client, L.L.C.") == payer_key("example client") == "example client"
    assert payer_key("LLC") == "llc"
