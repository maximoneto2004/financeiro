from datetime import date

import pytest

from app.modules.finance.pluggy.client import PluggyAPIError, PluggyClient
from tests.pluggy_fake import ITEM_ID, FakePluggy


def test_follows_transaction_cursor_and_reuses_api_key() -> None:
    fake = FakePluggy()
    client = fake.client()
    txs = list(client.iter_transactions("acc-checking-pf", date(2026, 1, 1), date(2026, 12, 7)))
    assert [t.id for t in txs] == ["tx-0001", "tx-0002", "tx-0003", "tx-0004"]
    assert fake.auth_calls == 1


def test_lists_accounts_and_item() -> None:
    client = FakePluggy().client()
    assert [a.subtype for a in client.list_accounts(ITEM_ID)] == [
        "CHECKING_ACCOUNT",
        "CREDIT_CARD",
        "CHECKING_ACCOUNT",
    ]
    item = client.get_item(ITEM_ID)
    assert item.status == "UPDATED"
    assert item.connector is not None and item.connector.name == "Banco Exemplo"


def test_reauthenticates_on_401_and_waits_on_429() -> None:
    fake = FakePluggy()
    client = fake.client()
    client.get_item(ITEM_ID)
    fake.reject_key_once = True
    fake.rate_limit_next = 1
    client.get_item(ITEM_ID)
    assert fake.auth_calls == 2
    assert fake.sleeps == [2.0]


def test_bad_credentials_do_not_leak_in_error() -> None:
    fake = FakePluggy()
    client = PluggyClient(
        "client-id", "wrong-secret", "https://api.pluggy.test", http=fake.client()._http
    )
    with pytest.raises(PluggyAPIError) as exc:
        client.get_item(ITEM_ID)
    assert "wrong-secret" not in str(exc.value)
    assert exc.value.status_code == 401
