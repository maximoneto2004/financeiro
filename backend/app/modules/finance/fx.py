"""USD/BRL exchange rate from the Banco Central do Brasil PTAX (public, free, no key).

Endpoint (Olinda OData): CotacaoDolarPeriodo(dataInicial, dataFinalCotacao) with dates as
'MM-DD-YYYY'. Each value has cotacaoCompra, cotacaoVenda and dataHoraCotacao. The selling rate
(cotacaoVenda) of the latest bulletin is used. Results are cached in app_meta so the dashboard
keeps working offline.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app import clock
from app.core_models import AppMeta

log = logging.getLogger(__name__)

PTAX_URL = (
    "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
    "CotacaoDolarPeriodo(dataInicial=@dataInicial,dataFinalCotacao=@dataFinalCotacao)"
)
CACHE_KEY = "finance.fx.usd_brl"
CACHE_TTL = timedelta(hours=6)


@dataclass(frozen=True)
class Rate:
    value: Decimal  # BRL per 1 USD
    quoted_on: date
    stale: bool = False  # True when it came from cache after a failed refresh


def _fmt(d: date) -> str:
    return d.strftime("%m-%d-%Y")


def fetch_ptax(
    start: date, end: date, http: httpx.Client | None = None
) -> list[tuple[date, Decimal]]:
    params = {
        "@dataInicial": f"'{_fmt(start)}'",
        "@dataFinalCotacao": f"'{_fmt(end)}'",
        "$format": "json",
    }
    client = http or httpx.Client(timeout=15.0)
    try:
        response = client.get(PTAX_URL, params=params)
        response.raise_for_status()
        payload: dict[str, Any] = response.json()
    finally:
        if http is None:
            client.close()
    out: list[tuple[date, Decimal]] = []
    for row in payload.get("value", []):
        sell = row.get("cotacaoVenda")
        stamp = str(row.get("dataHoraCotacao", ""))[:10]
        if sell is None or not stamp:
            continue
        out.append((date.fromisoformat(stamp), Decimal(str(sell))))
    out.sort()
    return out


def _read_cache(session: Session) -> dict[str, Any] | None:
    row = session.get(AppMeta, CACHE_KEY)
    if row is None:
        return None
    try:
        data: dict[str, Any] = json.loads(row.value)
        return data
    except ValueError:
        return None


def _write_cache(session: Session, rate: Decimal, quoted_on: date) -> None:
    value = json.dumps(
        {
            "rate": str(rate),
            "quoted_on": quoted_on.isoformat(),
            "fetched_at": datetime.now(UTC).isoformat(),
        }
    )
    row = session.get(AppMeta, CACHE_KEY)
    if row is None:
        session.add(AppMeta(key=CACHE_KEY, value=value))
    else:
        row.value = value
    session.flush()


def usd_brl(session: Session, http: httpx.Client | None = None) -> Rate | None:
    """Latest PTAX selling rate, refreshed at most every 6 hours."""
    cached = _read_cache(session)
    if cached:
        fetched_at = datetime.fromisoformat(cached["fetched_at"])
        if datetime.now(UTC) - fetched_at < CACHE_TTL:
            return Rate(Decimal(cached["rate"]), date.fromisoformat(cached["quoted_on"]))
    today = clock.today()
    try:
        quotes = fetch_ptax(today - timedelta(days=10), today, http)
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("PTAX fetch failed: %s", exc.__class__.__name__)
        quotes = []
    if quotes:
        quoted_on, rate = quotes[-1]
        _write_cache(session, rate, quoted_on)
        return Rate(rate, quoted_on)
    if cached:
        return Rate(Decimal(cached["rate"]), date.fromisoformat(cached["quoted_on"]), stale=True)
    return None


def convert_cents(amount_cents: int, rate: Decimal) -> int:
    return int((Decimal(amount_cents) * rate).quantize(Decimal("1")))
