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


# -- daily rates for any currency (foreign accounts) -------------------------------------------

PTAX_CURRENCY_URL = (
    "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
    "CotacaoMoedaPeriodo(moeda=@moeda,dataInicial=@dataInicial,dataFinalCotacao=@dataFinalCotacao)"
)
DAILY_CACHE_PREFIX = "finance.fx.daily."


class FxUnavailableError(Exception):
    """No PTAX quote (online or cached) to convert a foreign-currency amount."""


def fetch_ptax_currency(
    currency: str, start: date, end: date, http: httpx.Client | None = None
) -> list[tuple[date, Decimal]]:
    """Closing PTAX selling rate per day for a currency (BRL per unit)."""
    if currency == "USD":
        return fetch_ptax(start, end, http)
    params = {
        "@moeda": f"'{currency}'",
        "@dataInicial": f"'{_fmt(start)}'",
        "@dataFinalCotacao": f"'{_fmt(end)}'",
        "$format": "json",
    }
    client = http or httpx.Client(timeout=15.0)
    try:
        response = client.get(PTAX_CURRENCY_URL, params=params)
        response.raise_for_status()
        payload: dict[str, Any] = response.json()
    finally:
        if http is None:
            client.close()
    by_day: dict[date, Decimal] = {}
    for row in payload.get("value", []):
        sell = row.get("cotacaoVenda")
        stamp = str(row.get("dataHoraCotacao", ""))[:10]
        kind = str(row.get("tipoBoletim", "Fechamento"))
        if sell is None or not stamp:
            continue
        day = date.fromisoformat(stamp)
        if kind.startswith("Fechamento") or day not in by_day:
            by_day[day] = Decimal(str(sell))  # the closing bulletin wins over intraday ones
    return sorted(by_day.items())


class RateBook:
    """Daily PTAX rates per currency, fetched once per range and kept in app_meta.

    A day without a bulletin (weekend, holiday, today before it is published) uses the latest
    earlier quote. Offline, the cached quotes are used; with none, FxUnavailableError.
    """

    def __init__(self, session: Session, http: httpx.Client | None = None) -> None:
        self.session = session
        self.http = http
        self._quotes: dict[str, dict[date, Decimal]] = {}
        self._loaded: dict[str, date] = {}

    def _cache(self, currency: str) -> dict[date, Decimal]:
        if currency not in self._quotes:
            row = self.session.get(AppMeta, DAILY_CACHE_PREFIX + currency)
            data: dict[str, str] = {}
            if row is not None:
                try:
                    data = json.loads(row.value)
                except ValueError:
                    data = {}
            self._quotes[currency] = {date.fromisoformat(k): Decimal(v) for k, v in data.items()}
        return self._quotes[currency]

    def _save(self, currency: str) -> None:
        quotes = self._quotes[currency]
        value = json.dumps({d.isoformat(): str(r) for d, r in sorted(quotes.items())})
        key = DAILY_CACHE_PREFIX + currency
        row = self.session.get(AppMeta, key)
        if row is None:
            self.session.add(AppMeta(key=key, value=value))
        else:
            row.value = value
        self.session.flush()

    def load(self, currency: str, start: date) -> None:
        """Make sure quotes from `start` (minus a margin for weekends) to today are known."""
        start = start - timedelta(days=10)
        if self._loaded.get(currency, date.max) <= start:
            return
        quotes = self._cache(currency)
        today = clock.today()
        try:
            fetched = fetch_ptax_currency(currency, start, today, self.http)
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("PTAX %s fetch failed: %s", currency, exc.__class__.__name__)
            return
        quotes.update(fetched)
        if fetched:
            self._save(currency)
        self._loaded[currency] = start

    def rate(self, currency: str, day: date) -> Decimal:
        quotes = self._cache(currency)
        earlier = [d for d in quotes if d <= day]
        if earlier:
            return quotes[max(earlier)]
        if quotes:  # older than anything we know: the earliest quote is the best guess
            return quotes[min(quotes)]
        raise FxUnavailableError(f"cotação {currency}/BRL indisponível (sem internet?)")
