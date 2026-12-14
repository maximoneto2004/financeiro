import json
from datetime import UTC, date, datetime
from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import clock
from app.api.deps import OwnerFilter
from app.core_models import AppMeta
from app.modules.finance import fx
from app.modules.finance.defaults import category_paths, ensure_default_categories
from app.modules.finance.fx import Rate
from app.modules.finance.insights import expected_incomes, forecast
from app.modules.finance.models import (
    Account,
    AccountType,
    Budget,
    OwnerType,
    RecurringIncome,
    Source,
    Transaction,
)

TODAY = date(2026, 12, 10)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clock, "today", lambda: TODAY)


@pytest.fixture
def accounts(session: Session) -> dict[str, Account]:
    ensure_default_categories(session)
    out = {}
    for key, owner in (("pf", OwnerType.PF), ("pj", OwnerType.PJ)):
        acc = Account(
            external_id=key,
            institution="Banco X",
            name=key,
            type=AccountType.CHECKING,
            owner_type=owner,
            source=Source.MANUAL,
        )
        session.add(acc)
        out[key] = acc
    session.flush()
    return out


def add(session: Session, acc: Account, day: date, cents: int, desc: str, cat: str) -> None:
    paths = category_paths(session)
    session.add(
        Transaction(
            external_id=f"{acc.external_id}-{day}-{desc}-{cents}",
            account_id=acc.id,
            date=day,
            amount_cents=cents,
            description=desc,
            category_id=paths[cat],
            source=Source.MANUAL,
        )
    )


def test_forecast_blends_pace_with_history(session: Session, accounts: dict[str, Account]) -> None:
    pf = accounts["pf"]
    for month in (9, 10, 11):  # R$ 3.000 per past month
        add(session, pf, date(2026, month, 15), -300_000, "Mercado", "Alimentação/Mercado")
    add(session, pf, date(2026, 12, 2), -200_000, "Mercado", "Alimentação/Mercado")
    session.flush()

    result = forecast(session, OwnerFilter.ALL, 2026, 12, TODAY, [])
    assert result.is_current_month
    assert result.days_elapsed == 10
    assert result.expense_so_far_cents == 200_000
    # pace 20.000/day, history ~9.782/day, weight 10/31
    assert 13_000 < result.daily_expense_rate_cents < 14_000
    assert result.projected_expense_cents == 200_000 + result.daily_expense_rate_cents * 21
    assert result.points[9].actual_cents == -200_000
    assert result.points[10].actual_cents is None
    assert result.points[-1].projected_cents == -result.projected_expense_cents


def test_usd_income_pending_then_received(session: Session, accounts: dict[str, Account]) -> None:
    session.add(
        RecurringIncome(
            name="Salário",
            currency="USD",
            amount_cents=400_000,
            day_of_month=15,
            owner_type=OwnerType.PJ,
        )
    )
    session.flush()
    rate = Rate(Decimal("5.0000"), date(2026, 12, 9))
    pending = expected_incomes(session, OwnerFilter.ALL, 2026, 12, rate)
    assert pending[0].expected_brl_cents == 2_000_000
    assert pending[0].received is None
    result = forecast(session, OwnerFilter.ALL, 2026, 12, TODAY, pending)
    assert result.pending_income_cents == 2_000_000

    add(session, accounts["pj"], date(2026, 12, 16), 1_950_000, "Wire Exemplo", "Receitas")
    session.flush()
    received = expected_incomes(session, OwnerFilter.ALL, 2026, 12, rate)
    assert received[0].received is not None
    assert received[0].received.effective_rate == Decimal("4.8750")
    # Only PF filter hides PJ income.
    assert expected_incomes(session, OwnerFilter.PF, 2026, 12, rate) == []


def test_fetch_ptax_parses_latest_selling_rate() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert "CotacaoDolarPeriodo" in request.url.path
        return httpx.Response(
            200,
            json={
                "value": [
                    {
                        "cotacaoCompra": 5.01,
                        "cotacaoVenda": 5.02,
                        "dataHoraCotacao": "2026-12-08 13:04:00.1",
                    },
                    {
                        "cotacaoCompra": 5.11,
                        "cotacaoVenda": 5.12,
                        "dataHoraCotacao": "2026-12-09 13:05:00.2",
                    },
                ]
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    quotes = fx.fetch_ptax(date(2026, 12, 1), date(2026, 12, 10), client)
    assert quotes[-1] == (date(2026, 12, 9), Decimal("5.12"))


def test_usd_brl_falls_back_to_stale_cache(session: Session) -> None:
    session.add(
        AppMeta(
            key=fx.CACHE_KEY,
            value=json.dumps(
                {
                    "rate": "5.5",
                    "quoted_on": "2026-11-01",
                    "fetched_at": "2026-11-01T00:00:00+00:00",
                }
            ),
        )
    )
    session.flush()
    failing = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    rate = fx.usd_brl(session, failing)
    assert rate is not None and rate.stale and rate.value == Decimal("5.5")


def test_dashboard_endpoint(
    client: TestClient, session: Session, accounts: dict[str, Account]
) -> None:
    add(session, accounts["pf"], date(2026, 12, 3), -6_000, "iFood", "Alimentação/Delivery")
    add(session, accounts["pf"], date(2026, 12, 4), -4_000, "iFood", "Alimentação/Delivery")
    add(session, accounts["pf"], date(2026, 11, 4), -5_000, "iFood", "Alimentação/Delivery")
    add(session, accounts["pj"], date(2026, 12, 5), 1_000_000, "Cliente", "Receitas/Clientes PJ")
    paths = category_paths(session)
    session.add(
        Budget(category_id=paths["Alimentação/Delivery"], month="2026-12", limit_cents=30_000)
    )
    session.add(
        AppMeta(
            key=fx.CACHE_KEY,
            value=json.dumps(
                {
                    "rate": "5",
                    "quoted_on": "2026-12-09",
                    "fetched_at": datetime.now(UTC).isoformat(),
                }
            ),
        )
    )
    session.commit()
    client.post(
        "/api/finance/recurring-incomes",
        json={"name": "Salário", "amount_cents": 100_000, "day_of_month": 20},
    )

    body = client.get("/api/finance/dashboard").json()
    assert body["month"] == "2026-12"
    assert body["current"] == {
        "month": "2026-12",
        "income_cents": 1_000_000,
        "expense_cents": 10_000,
    }
    assert body["previous"]["expense_cents"] == 5_000
    assert body["delivery"] == {
        "spent_cents": 10_000,
        "orders": 2,
        "previous_cents": 5_000,
        "limit_cents": 30_000,
        "category_id": paths["Alimentação/Delivery"],
    }
    assert body["by_category"][0]["name"] == "Alimentação"
    assert len(body["evolution"]) == 12
    assert {o["owner"]: o["income_cents"] for o in body["by_owner"]} == {"PF": 0, "PJ": 1_000_000}
    assert body["incomes"][0]["expected_brl_cents"] == 500_000
    assert body["forecast"]["pending_income_cents"] == 500_000
    assert body["fx"]["rate"] == "5"

    pf = client.get("/api/finance/dashboard", params={"owner": "PF"}).json()
    assert pf["current"]["income_cents"] == 0
    assert pf["incomes"] == []


def test_day_summary_groups_by_category(
    client: TestClient, session: Session, accounts: dict[str, Account]
) -> None:
    add(session, accounts["pf"], date(2026, 12, 3), -6_000, "IFOOD *Pizza", "Alimentação/Delivery")
    add(session, accounts["pf"], date(2026, 12, 3), -2_000, "Mercado", "Alimentação/Mercado")
    add(session, accounts["pf"], date(2026, 12, 4), -9_000, "Outro dia", "Alimentação/Mercado")
    session.commit()
    body = client.get("/api/finance/day", params={"day": "2026-12-03"}).json()
    assert body["expense_cents"] == 8_000
    assert body["count"] == 2
    assert [c["name"] for c in body["categories"]] == ["Alimentação"]
    assert body["items"][0]["amount_cents"] == 6_000
