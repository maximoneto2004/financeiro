"""Wise API sync with fictitious data (no real names or amounts)."""

from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.config import Settings
from app.modules.finance import fx
from app.modules.finance.defaults import ensure_default_categories, ensure_default_rules
from app.modules.finance.models import Account, OwnerType, Source, Transaction, TransactionStatus
from app.modules.finance.wise import (
    WiseClient,
    WiseError,
    entries_from_activity,
    parse_amount,
    run_wise_sync,
)

TZ = ZoneInfo("America/Fortaleza")


@pytest.fixture(autouse=True)
def fixed(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(clock, "today", lambda: date(2026, 12, 22))
    quotes = [(date(2026, 12, 14), Decimal("5.40")), (date(2026, 12, 19), Decimal("5.50"))]
    monkeypatch.setattr(fx, "fetch_ptax_currency", lambda *a, **k: quotes)
    yield


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, wise_api_token="test-token", scheduler_enabled=False)


@pytest.fixture
def db(session: Session) -> Session:
    ensure_default_categories(session)
    ensure_default_rules(session)
    session.commit()
    return session


def _activity(
    ident: str, kind: str, primary: str, secondary: str = "", **extra: Any
) -> dict[str, Any]:
    return {
        "id": ident,
        "type": kind,
        "status": extra.get("status", "COMPLETED"),
        "title": extra.get("title", "<strong>Example Client LLC</strong>"),
        "description": extra.get("description", ""),
        "primaryAmount": primary,
        "secondaryAmount": secondary,
        "createdOn": extra.get("created", "2026-12-15T14:00:00.000Z"),
    }


ACTIVITIES = [
    _activity("a1", "TRANSFER", "<positive>+ 1,000.00 USD</positive>"),
    _activity(
        "a2",
        "TRANSFER",
        "5,480.00 BRL",
        "1,000.00 USD",
        title="<strong>Own Account</strong>",
        description="Sent",
        created="2026-12-19T15:00:00.000Z",
    ),
    _activity("a3", "CARD_PAYMENT", "10.00 EUR", "11.00 USD", title="<strong>Cafe</strong>"),
    _activity("a4", "TRANSFER", "<positive>+ 50.00 USD</positive>", status="CANCELLED"),
    _activity(
        "a5", "BALANCE_DEPOSIT", "<positive>+ 25 BRL</positive>", title="To <strong>BRL</strong>"
    ),
]


class FakeWise:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.calls.append(path)
        assert request.method == "GET"  # read-only, never anything else
        if request.headers.get("Authorization") != "Bearer test-token":
            return httpx.Response(401, json={"error": "unauthorized"})
        if path == "/v2/profiles":
            return httpx.Response(
                200, json=[{"id": 1, "type": "PERSONAL"}, {"id": 2, "type": "BUSINESS"}]
            )
        if path == "/v4/profiles/1/balances":
            return httpx.Response(200, json=[])
        if path == "/v4/profiles/2/balances":
            return httpx.Response(
                200,
                json=[
                    {"id": 10, "currency": "USD", "amount": {"value": 120.5, "currency": "USD"}},
                    {"id": 11, "currency": "BRL", "amount": {"value": 0, "currency": "BRL"}},
                ],
            )
        if path == "/v1/profiles/1/activities":
            return httpx.Response(200, json={"activities": [], "cursor": None})
        if path == "/v1/profiles/2/activities":
            if request.url.params.get("nextCursor") == "page2":
                return httpx.Response(200, json={"activities": ACTIVITIES[3:], "cursor": None})
            return httpx.Response(200, json={"activities": ACTIVITIES[:3], "cursor": "page2"})
        return httpx.Response(404, json={})

    def client(self, settings: Settings) -> WiseClient:
        http = httpx.Client(
            base_url="https://wise.test", transport=httpx.MockTransport(self.handler)
        )
        return WiseClient(settings, http=http)


def test_parse_amount() -> None:
    money = parse_amount("<positive>+ 1,234.56 USD</positive>")
    assert money is not None and (money.cents, money.currency, money.inflow) == (
        123456,
        "USD",
        True,
    )
    out = parse_amount("5,480.00 BRL")
    assert out is not None and (out.cents, out.inflow) == (548000, False)
    assert parse_amount("") is None


def test_outgoing_uses_balance_side_and_real_brl() -> None:
    (entry,) = entries_from_activity(ACTIVITIES[1], 2, TZ)
    assert entry.currency == "USD" and entry.cents == -100000
    assert entry.brl_cents == -548000
    assert entry.day == date(2026, 12, 19)
    assert entries_from_activity(ACTIVITIES[3], 2, TZ) == []  # cancelled


def test_conversion_is_two_internal_legs() -> None:
    activity = _activity(
        "c1", "BALANCE_CONVERSION", "<positive>+ 540.00 BRL</positive>", "100.00 USD"
    )
    out, inn = entries_from_activity(activity, 2, TZ)
    assert (out.currency, out.cents, out.brl_cents) == ("USD", -10000, -54000)
    assert (inn.currency, inn.cents, inn.brl_cents) == ("BRL", 54000, 54000)
    assert out.internal and inn.internal


def test_sync_creates_accounts_and_converts(db: Session, settings: Settings) -> None:
    fake = FakeWise()
    created = run_wise_sync(db, settings, fake.client(settings))
    assert created == 4
    assert {c for c in fake.calls} >= {"/v2/profiles", "/v1/profiles/2/activities"}

    usd = db.scalar(select(Account).where(Account.external_id == "wise-2-USD"))
    assert usd is not None and usd.currency == "USD" and usd.owner_type == OwnerType.PJ
    assert usd.source == Source.WISE_API
    assert usd.balance_original_cents == 12050 and usd.balance_cents == 66275  # 120.50 x 5.50

    txs = {t.external_id: t for t in db.scalars(select(Transaction))}
    received = txs["wise-a1"]
    assert received.amount_cents == 540000  # US$ 1,000 at PTAX 5.40 (Dec 14, before the 15th)
    assert received.currency == "USD" and received.original_amount_cents == 100000
    sent = txs["wise-a2"]
    assert sent.amount_cents == -548000 and sent.original_amount_cents == -100000
    card = txs["wise-a3"]
    assert card.original_amount_cents == -1100 and card.amount_cents == -5940
    deposit = txs["wise-a5"]
    assert deposit.currency == "BRL" and deposit.amount_cents == 2500
    assert deposit.original_amount_cents is None
    assert "wise-a4" not in txs
    assert all(t.status == TransactionStatus.POSTED for t in txs.values())

    again = run_wise_sync(db, settings, fake.client(settings))
    assert again == 0  # never duplicates


def test_bad_token_is_reported(db: Session, settings: Settings) -> None:
    fake = FakeWise()
    other = Settings(_env_file=None, wise_api_token="wrong", scheduler_enabled=False)
    with pytest.raises(WiseError, match="401"):
        run_wise_sync(db, other, fake.client(other))
    assert db.scalar(select(Account).where(Account.source == Source.WISE_API)) is None
