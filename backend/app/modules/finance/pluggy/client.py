"""Minimal synchronous Pluggy API client (https://docs.pluggy.ai).

Endpoints used (checked against the docs on 2026-12-07):
- POST /auth                      -> {"apiKey"} (valid ~2h; reused, refreshed on 401)
- GET  /items/{id}                -> item status, error, consentExpiresAt, lastUpdatedAt
- GET  /accounts?itemId=          -> page/totalPages/results (page size up to 500)
- GET  /v2/transactions?accountId=&dateFrom=&dateTo= -> results + `next` cursor query string
`GET /v2/items` is not available for Meu Pluggy items, so item ids come from configuration.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Iterator
from datetime import date
from typing import Any

import httpx

from app.modules.finance.pluggy.schemas import (
    AccountsPage,
    PluggyAccount,
    PluggyItem,
    PluggyTransaction,
    TransactionsPage,
)

log = logging.getLogger(__name__)

API_KEY_TTL_SECONDS = 100 * 60  # Pluggy keys last ~2h; renew a little earlier.
MAX_RATE_LIMIT_WAIT = 65


class PluggyAPIError(Exception):
    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(f"Pluggy API error {status_code}: {message}")
        self.status_code = status_code


class PluggyClient:
    def __init__(
        self,
        client_id: str,
        client_secret: str,
        base_url: str = "https://api.pluggy.ai",
        http: httpx.Client | None = None,
        sleep: Any = time.sleep,
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._http = http or httpx.Client(base_url=base_url, timeout=30.0)
        self._sleep = sleep
        self._api_key: str | None = None
        self._api_key_at = 0.0

    def close(self) -> None:
        self._http.close()

    # -- auth -------------------------------------------------------------------------------
    def _authenticate(self) -> str:
        response = self._http.post(
            "/auth", json={"clientId": self._client_id, "clientSecret": self._client_secret}
        )
        if response.status_code != 200:
            # Never include the response body: it could echo credentials.
            raise PluggyAPIError(response.status_code, "falha na autenticação (confira o .env)")
        self._api_key = str(response.json()["apiKey"])
        self._api_key_at = time.monotonic()
        return self._api_key

    def _key(self) -> str:
        if self._api_key is None or time.monotonic() - self._api_key_at > API_KEY_TTL_SECONDS:
            return self._authenticate()
        return self._api_key

    # -- transport --------------------------------------------------------------------------
    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        retried_auth = False
        for _attempt in range(4):
            response = self._http.get(path, params=params, headers={"X-API-KEY": self._key()})
            if response.status_code == 401 and not retried_auth:
                retried_auth = True
                self._api_key = None
                continue
            if response.status_code == 429:
                wait = _reset_seconds(response)
                log.warning("Pluggy rate limit hit; waiting %ss", wait)
                self._sleep(wait)
                continue
            if response.status_code >= 400:
                raise PluggyAPIError(response.status_code, _safe_message(response))
            return response.json()
        raise PluggyAPIError(429, "limite de requisições excedido")

    # -- resources --------------------------------------------------------------------------
    def get_item(self, item_id: str) -> PluggyItem:
        return PluggyItem.model_validate(self._get(f"/items/{item_id}"))

    def list_accounts(self, item_id: str) -> list[PluggyAccount]:
        accounts: list[PluggyAccount] = []
        page = 1
        while True:
            data = AccountsPage.model_validate(
                self._get("/accounts", {"itemId": item_id, "pageSize": 500, "page": page})
            )
            accounts.extend(data.results)
            if page >= data.totalPages:
                return accounts
            page += 1

    def iter_transactions(
        self, account_id: str, date_from: date | None = None, date_to: date | None = None
    ) -> Iterator[PluggyTransaction]:
        params: dict[str, Any] = {"accountId": account_id}
        if date_from:
            params["dateFrom"] = date_from.isoformat()
        if date_to:
            params["dateTo"] = date_to.isoformat()
        while True:
            data = TransactionsPage.model_validate(self._get("/v2/transactions", params))
            yield from data.results
            if not data.next:
                return
            after = httpx.URL("/v2/transactions" + data.next).params.get("after")
            if not after:
                return
            params = {**params, "after": after}


def _reset_seconds(response: httpx.Response) -> float:
    for header in ("RateLimit-Reset", "Retry-After"):
        value = response.headers.get(header)
        if value:
            try:
                return min(max(float(value), 1.0), MAX_RATE_LIMIT_WAIT)
            except ValueError:
                continue
    return 60.0


def _safe_message(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.reason_phrase
    if isinstance(body, dict):
        return str(body.get("message") or body.get("code") or response.reason_phrase)[:200]
    return response.reason_phrase
