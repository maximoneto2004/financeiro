from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import clock
from app.modules.finance.defaults import category_paths, ensure_default_categories
from app.modules.finance.goals import ensure_default_net_worth_goals
from app.modules.finance.models import Account, AccountType, OwnerType, Source, Transaction

TODAY = date(2026, 12, 10)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clock, "today", lambda: TODAY)


@pytest.fixture
def paths(session: Session) -> dict[str, int]:
    ensure_default_categories(session)
    ensure_default_net_worth_goals(session)
    acc = Account(
        external_id="pf",
        institution="Banco X",
        name="PF",
        type=AccountType.CHECKING,
        owner_type=OwnerType.PF,
        source=Source.MANUAL,
        balance_cents=1_500_000,
    )
    session.add(acc)
    session.flush()
    p = category_paths(session)
    for day, cents, cat in (
        (date(2026, 12, 2), -25_000, "Alimentação/Delivery"),
        (date(2026, 12, 3), -10_000, "Alimentação/Mercado"),
        (date(2026, 12, 5), 500_000, "Receitas"),
    ):
        session.add(
            Transaction(
                external_id=f"t{day}",
                account_id=acc.id,
                date=day,
                amount_cents=cents,
                description="x",
                category_id=p[cat],
                source=Source.MANUAL,
            )
        )
    session.commit()
    return p


def test_budgets_carry_forward_and_roll_up_children(
    client: TestClient, paths: dict[str, int]
) -> None:
    client.put(
        "/api/finance/budgets",
        json={
            "category_id": paths["Alimentação/Delivery"],
            "limit_cents": 30_000,
            "month": "2026-11",
        },
    )
    client.put(
        "/api/finance/budgets",
        json={"category_id": paths["Alimentação"], "limit_cents": 30_000, "month": "2026-12"},
    )
    lines = {b["category_name"]: b for b in client.get("/api/finance/budgets").json()}
    assert lines["Delivery"]["spent_cents"] == 25_000
    assert lines["Delivery"]["status"] == "warning"
    assert lines["Delivery"]["inherited_from"] == "2026-11"
    assert lines["Alimentação"]["spent_cents"] == 35_000
    assert lines["Alimentação"]["status"] == "over"

    # Zero removes the limit from that month on.
    client.put(
        "/api/finance/budgets",
        json={"category_id": paths["Alimentação"], "limit_cents": 0},
    )
    names = {b["category_name"] for b in client.get("/api/finance/budgets").json()}
    assert names == {"Delivery"}


def test_goals_overview_net_worth_levels(client: TestClient, paths: dict[str, int]) -> None:
    client.put(
        "/api/finance/goals/monthly", json={"max_spend_cents": 70_000, "save_target_cents": 200_000}
    )
    client.post("/api/finance/assets", json={"name": "Investimentos", "value_cents": 600_000})
    body = client.get("/api/finance/goals").json()

    monthly = body["monthly"]
    assert monthly["spent_cents"] == 35_000
    assert monthly["spend_share"] == 50
    assert monthly["saved_cents"] == 465_000
    assert monthly["save_share"] == 232

    nw = body["net_worth"]
    assert nw["value_cents"] == 2_100_000
    assert nw["level"] == 1
    assert nw["next_goal"]["target_cents"] == 3_000_000
    assert nw["next_goal"]["share"] == 70
    assert nw["goals"][0]["achieved_at"] == "2026-12-10"
    assert nw["history"] == [["2026-12-10", 2_100_000]]


def test_funds_and_movements(client: TestClient, paths: dict[str, int]) -> None:
    fund = client.post(
        "/api/finance/funds", json={"name": "Reserva de emergência", "target_cents": 1_000_000}
    ).json()
    client.post(f"/api/finance/funds/{fund['id']}/movements", json={"amount_cents": 300_000})
    status = client.post(
        f"/api/finance/funds/{fund['id']}/movements",
        json={"amount_cents": -50_000, "note": "saque"},
    ).json()
    assert status["balance_cents"] == 250_000
    assert status["share"] == 25
    movements = client.get(f"/api/finance/funds/{fund['id']}/movements").json()
    assert [m["amount_cents"] for m in movements] == [-50_000, 300_000]
    too_much = client.post(
        f"/api/finance/funds/{fund['id']}/movements", json={"amount_cents": -300_000}
    )
    assert too_much.status_code == 422
