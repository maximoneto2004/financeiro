"""In-memory fake of the Pluggy API built from fictitious JSON fixtures."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx

from app.modules.finance.pluggy.client import PluggyClient

FIXTURES = Path(__file__).parent / "fixtures" / "pluggy"
ITEM_ID = "11111111-aaaa-4bbb-8ccc-000000000001"


def load(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class FakePluggy:
    def __init__(self) -> None:
        self.item: dict[str, Any] = load("item.json")
        self.accounts: dict[str, Any] = load("accounts.json")
        self.transactions: dict[str, list[dict[str, Any]]] = {
            "acc-checking-pf": [
                load("transactions_checking_page1.json"),
                load("transactions_checking_page2.json"),
            ],
            "acc-card-pf": [load("transactions_card.json")],
            "acc-checking-pj": [load("transactions_pj.json")],
        }
        self.calls: list[str] = []
        self.auth_calls = 0
        self.rate_limit_next = 0
        self.reject_key_once = False
        self.item_missing = False
        self.accounts_missing = False

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.calls.append(path)
        if path == "/auth":
            body = json.loads(request.content)
            if body != {"clientId": "client-id", "clientSecret": "client-secret"}:
                return httpx.Response(401, json={"message": "bad credentials"})
            self.auth_calls += 1
            return httpx.Response(200, json={"apiKey": f"key-{self.auth_calls}"})
        if self.reject_key_once:
            self.reject_key_once = False
            return httpx.Response(401, json={"message": "expired key"})
        if not request.headers.get("X-API-KEY", "").startswith("key-"):
            return httpx.Response(403, json={"message": "missing key"})
        if self.rate_limit_next:
            self.rate_limit_next -= 1
            return httpx.Response(429, headers={"RateLimit-Reset": "2"}, json={"code": 429})
        if path.startswith("/items/") and self.item_missing:
            return httpx.Response(404, json={"code": 404, "message": "item not found"})
        if path == "/accounts" and self.accounts_missing:
            return httpx.Response(404, json={"code": 404, "message": "item not found"})
        if path.startswith("/items/"):
            return httpx.Response(200, json=self.item)
        if path == "/accounts":
            return httpx.Response(200, json=self.accounts)
        if path == "/v2/transactions":
            pages = self.transactions.get(request.url.params["accountId"], [])
            index = 1 if request.url.params.get("after") == "cursor/page2" else 0
            return httpx.Response(200, json=pages[index] if pages else {"results": []})
        return httpx.Response(404, json={"message": "not found"})

    def client(self) -> PluggyClient:
        http = httpx.Client(
            base_url="https://api.pluggy.test", transport=httpx.MockTransport(self.handler)
        )
        self.sleeps: list[float] = []
        return PluggyClient(
            "client-id",
            "client-secret",
            "https://api.pluggy.test",
            http=http,
            sleep=self.sleeps.append,
        )
