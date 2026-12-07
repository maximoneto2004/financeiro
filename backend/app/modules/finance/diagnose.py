"""Explain subscription detection for one merchant key, without printing descriptions.

Usage (from backend/, with the venv): python -m app.modules.finance.diagnose apple
"""

from __future__ import annotations

import statistics
import sys

from app import clock
from app.api.deps import OwnerFilter
from app.db import SessionLocal
from app.modules.finance.recurring import BRAND_KEYS, _bands, _evaluate, _groups, _month


def main(key: str) -> None:
    today = clock.today()
    with SessionLocal() as session:
        groups = _groups(session, OwnerFilter.ALL, today)
    rows = groups.get(key)
    if not rows:
        close = sorted(k for k in groups if key in k)
        print(f"Nenhuma saída com a chave {key!r}. Chaves parecidas: {close[:20]}")
        return
    lenient = key in BRAND_KEYS
    print(f"{key}: {len(rows)} cobranças (marca conhecida: {lenient})")
    per_month: dict[str, list[int]] = {}
    for day, cents, *_ in rows:
        per_month.setdefault(_month(day), []).append(cents)
    for month, values in sorted(per_month.items()):
        print(f"  {month}: {len(values)}x, total {sum(values) / 100:.2f}")
    print(f"  grupo inteiro: {_evaluate(rows, today, lenient=lenient)}")
    for band in _bands(rows):
        median = statistics.median(r[1] for r in band) / 100
        result = _evaluate(band, today, lenient=lenient)
        print(f"  faixa ~{median:.2f}: {len(band)}x, última {band[-1][0]} -> {result}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "apple")
