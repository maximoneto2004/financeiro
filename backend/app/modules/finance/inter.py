"""Banco Inter PJ (Empresas) API: reads the business account statement directly.

Only for when the PJ account does not show up in Meu Pluggy. Needs the API integration created in
the Inter Empresas app (client id/secret plus the .crt and .key certificate files), with the
"Consultar extrato" (extrato.read) permission. OAuth client credentials over mutual TLS.

Endpoints (Inter developer docs, banking v2): POST /oauth/v2/token, then
GET /banking/v2/extrato/completo?dataInicio&dataFim&pagina&tamanhoPagina. Field names are read
defensively; confirm against developers.inter.co when turning this on.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.config import Settings
from app.core_models import AppMeta
from app.modules.finance.categorize import Categorizer
from app.modules.finance.models import (
    Account,
    AccountType,
    OwnerType,
    Source,
    Transaction,
)
from app.modules.finance.transfers import detect_internal_transfers

ACCOUNT_EXTERNAL_ID = "inter-pj"
PAGE_SIZE = 50
WINDOW_DAYS = 89  # the statement endpoint accepts limited date ranges


class InterError(RuntimeError):
    pass


@dataclass
class InterTransaction:
    external_id: str
    date: date
    amount_cents: int
    description: str


class InterClient:
    def __init__(self, settings: Settings, http: httpx.Client | None = None) -> None:
        if not settings.inter_configured:
            raise InterError("API do Inter não configurada: preencha INTER_* no .env")
        self.settings = settings
        self.http = http or httpx.Client(
            base_url=settings.inter_base_url,
            cert=(settings.inter_cert_path, settings.inter_key_path),
            timeout=60,
        )
        self._token: str | None = None
        self._token_until = 0.0

    def close(self) -> None:
        self.http.close()

    def _auth(self) -> str:
        if self._token and time.monotonic() < self._token_until:
            return self._token
        response = self.http.post(
            "/oauth/v2/token",
            data={
                "client_id": self.settings.inter_client_id,
                "client_secret": self.settings.inter_client_secret.get_secret_value(),
                "grant_type": "client_credentials",
                "scope": "extrato.read",
            },
        )
        if response.status_code >= 400:
            raise InterError(f"Inter recusou a autenticação ({response.status_code})")
        data = response.json()
        self._token = str(data["access_token"])
        self._token_until = time.monotonic() + int(data.get("expires_in", 3600)) - 60
        return self._token

    def _headers(self) -> dict[str, str]:
        headers = {"Authorization": f"Bearer {self._auth()}"}
        if self.settings.inter_account_number:
            headers["x-conta-corrente"] = self.settings.inter_account_number
        return headers

    def statement(self, date_from: date, date_to: date) -> Iterator[InterTransaction]:
        start = date_from
        while start <= date_to:
            end = min(start + timedelta(days=WINDOW_DAYS), date_to)
            yield from self._window(start, end)
            start = end + timedelta(days=1)

    def _window(self, start: date, end: date) -> Iterator[InterTransaction]:
        page = 0
        while True:
            response = self.http.get(
                "/banking/v2/extrato/completo",
                params={
                    "dataInicio": start.isoformat(),
                    "dataFim": end.isoformat(),
                    "pagina": page,
                    "tamanhoPagina": PAGE_SIZE,
                },
                headers=self._headers(),
            )
            if response.status_code >= 400:
                raise InterError(f"Inter respondeu {response.status_code} ao ler o extrato")
            data = response.json()
            for item in data.get("transacoes", []):
                yield parse_transaction(item)
            total_pages = int(data.get("totalPaginas", 1) or 1)
            page += 1
            if page >= total_pages:
                return


def parse_transaction(item: dict[str, Any]) -> InterTransaction:
    raw_date = str(item.get("dataTransacao") or item.get("dataEntrada") or item.get("dataInclusao"))
    day = datetime.fromisoformat(raw_date[:10]).date()
    value = Decimal(str(item.get("valor", "0")))
    cents = int((value * 100).quantize(Decimal("1")))
    debit = str(item.get("tipoOperacao", "")).upper() == "D"
    cents = -abs(cents) if debit else abs(cents)
    title = str(item.get("titulo") or "").strip()
    detail = str(item.get("descricao") or "").strip()
    description = (title + (f" - {detail}" if detail and detail != title else "")) or "Inter PJ"
    ident = item.get("idTransacao") or item.get("codigoTransacao")
    if not ident:
        ident = hashlib.sha1(f"{day}|{cents}|{description}".encode()).hexdigest()[:20]
    return InterTransaction(f"inter-{ident}", day, cents, description[:255])


def ensure_account(session: Session) -> Account:
    account = session.scalar(select(Account).where(Account.external_id == ACCOUNT_EXTERNAL_ID))
    if account is None:
        account = Account(
            external_id=ACCOUNT_EXTERNAL_ID,
            institution="Banco Inter",
            name="Conta PJ",
            type=AccountType.CHECKING,
            owner_type=OwnerType.PJ,
            source=Source.INTER_API,
            active=True,
            owner_locked=True,
        )
        session.add(account)
        session.flush()
    return account


def sync_inter(session: Session, client: InterClient, history_days: int) -> int:
    """Import the PJ statement; returns how many new transactions were saved."""
    account = ensure_account(session)
    has_history = session.scalar(
        select(Transaction.id).where(Transaction.account_id == account.id).limit(1)
    )
    today = clock.today()
    start = today - timedelta(days=60 if has_history else history_days)
    categorizer = Categorizer(session)
    seen: dict[str, int] = {}
    created = 0
    for item in client.statement(start, today):
        # Two identical rows without an id on the same day are both real.
        count = seen.get(item.external_id, 0)
        seen[item.external_id] = count + 1
        external_id = item.external_id + (f"-{count}" if count else "")
        if session.scalar(select(Transaction.id).where(Transaction.external_id == external_id)):
            continue
        match = categorizer.categorize(
            item.description, item.description, amount_cents=item.amount_cents
        )
        session.add(
            Transaction(
                external_id=external_id,
                account_id=account.id,
                date=item.date,
                amount_cents=item.amount_cents,
                description=item.description,
                raw_description=item.description,
                category_id=match.category_id,
                category_source=match.source,
                source=Source.INTER_API,
            )
        )
        created += 1
    session.flush()
    return created


LAST_RUN_KEY = "inter_last_sync"


def run_inter_sync(session: Session, settings: Settings, client: InterClient | None = None) -> int:
    """Sync the PJ statement, remember the outcome for the status screen, and pair transfers."""
    own_client = client is None
    started = datetime.now(UTC).isoformat(timespec="seconds")
    try:
        active = client or InterClient(settings)
        try:
            created = sync_inter(session, active, settings.sync_history_days)
        finally:
            if own_client:
                active.close()
        detect_internal_transfers(session, since=clock.today() - timedelta(days=90))
        _remember(session, {"at": started, "new": created, "error": None})
        session.commit()
        return created
    except (InterError, httpx.HTTPError) as exc:
        session.rollback()
        message = str(exc) if isinstance(exc, InterError) else "Falha de conexão com o Inter"
        _remember(session, {"at": started, "new": 0, "error": message})
        session.commit()
        raise InterError(message) from exc


def last_run(session: Session) -> dict[str, Any] | None:
    meta = session.get(AppMeta, LAST_RUN_KEY)
    return json.loads(meta.value) if meta else None


def _remember(session: Session, data: dict[str, Any]) -> None:
    meta = session.get(AppMeta, LAST_RUN_KEY)
    if meta is None:
        session.add(AppMeta(key=LAST_RUN_KEY, value=json.dumps(data)))
    else:
        meta.value = json.dumps(data)
