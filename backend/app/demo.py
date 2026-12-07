"""Fictitious demo data so the UI has something to show before real data is synced.

Every record created here has an external_id starting with DEMO_PREFIX, so it can be
removed with `python -m app.seed --clear-demo` without touching real data.
"""

import random
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import clock
from app.defaults import CARD_BILL_PAYMENT, INTERNAL_TRANSFER, UNCATEGORIZED
from app.models import Account, AccountType, Category, OwnerType, Source, Transaction

DEMO_PREFIX = "demo-"
MONTHS_OF_HISTORY = 4


@dataclass
class _Ctx:
    session: Session
    rng: random.Random
    categories: dict[str, int]
    today: date
    seq: int = 0

    def add(
        self,
        account: Account,
        day: date,
        amount_cents: int,
        description: str,
        category: str,
        provider_category: str | None = None,
        internal: bool = False,
    ) -> None:
        if day > self.today:
            return
        self.seq += 1
        self.session.add(
            Transaction(
                external_id=f"{DEMO_PREFIX}tx-{self.seq:05d}",
                account_id=account.id,
                date=day,
                amount_cents=amount_cents,
                description=description,
                raw_description=description.upper(),
                category_id=self.categories[category],
                provider_category=provider_category,
                source=account.source,
                is_internal_transfer=internal,
            )
        )


def _category_paths(session: Session) -> dict[str, int]:
    """Map "Parent/Child" and top-level "Name" paths to category ids."""
    rows = session.scalars(select(Category)).all()
    by_id = {c.id: c for c in rows}
    paths: dict[str, int] = {}
    for c in rows:
        parent = by_id.get(c.parent_id) if c.parent_id else None
        paths[f"{parent.name}/{c.name}" if parent else c.name] = c.id
    return paths


def _month_starts(today: date, count: int) -> list[date]:
    starts = []
    year, month = today.year, today.month
    for _ in range(count):
        starts.append(date(year, month, 1))
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return list(reversed(starts))


def has_demo_data(session: Session) -> bool:
    return (
        session.scalar(select(Account.id).where(Account.external_id.like(f"{DEMO_PREFIX}%")))
        is not None
    )


def clear_demo_data(session: Session) -> None:
    demo_accounts = select(Account.id).where(Account.external_id.like(f"{DEMO_PREFIX}%"))
    session.execute(delete(Transaction).where(Transaction.account_id.in_(demo_accounts)))
    session.execute(delete(Account).where(Account.external_id.like(f"{DEMO_PREFIX}%")))
    session.flush()


def seed_demo_data(session: Session, today: date | None = None) -> int:
    """Create demo accounts and transactions. Returns the number of transactions created."""
    today = today or clock.today()
    ctx = _Ctx(session, random.Random(2026), _category_paths(session), today)

    def account(key: str, inst: str, name: str, kind: AccountType, owner: OwnerType) -> Account:
        acc = Account(
            external_id=f"{DEMO_PREFIX}{key}",
            institution=inst,
            name=name,
            type=kind,
            owner_type=owner,
            source=Source.PLUGGY,
        )
        session.add(acc)
        return acc

    pf = account("inter-pf", "Banco Inter", "Conta PF (demo)", AccountType.CHECKING, OwnerType.PF)
    card = account(
        "inter-card", "Banco Inter", "Cartão PF (demo)", AccountType.CREDIT_CARD, OwnerType.PF
    )
    pj = account("inter-pj", "Banco Inter", "Conta PJ (demo)", AccountType.CHECKING, OwnerType.PJ)
    picpay = account("picpay", "PicPay", "PicPay (demo)", AccountType.CHECKING, OwnerType.PF)
    session.flush()

    rng = ctx.rng
    for start in _month_starts(today, MONTHS_OF_HISTORY):

        def d(day: int, start: date = start) -> date:
            return start + timedelta(days=day - 1)

        # PJ: client revenue, accountant, transfer to PF (internal on both sides).
        ctx.add(pj, d(5), 1_500_000, "Pix recebido - Cliente Exemplo Ltda", "Receitas/Clientes PJ")
        ctx.add(pj, d(10), -25_000, "Contabilidade Exemplo", "Serviços/Contabilidade")
        ctx.add(pj, d(6), -800_000, "Pix enviado - Conta PF", INTERNAL_TRANSFER, internal=True)
        ctx.add(pf, d(6), 800_000, "Pix recebido - Conta PJ", INTERNAL_TRANSFER, internal=True)

        # PF fixed bills.
        ctx.add(pf, d(8), -180_000, "Aluguel", "Moradia/Aluguel", "Housing")
        ctx.add(pf, d(12), -rng.randint(18_000, 26_000), "Conta de energia", "Moradia/Energia")
        ctx.add(pf, d(15), -9_990, "Provedor de internet", "Moradia/Internet", "Telecom")
        ctx.add(pf, d(28), rng.randint(3_000, 6_000), "Rendimento CDB", "Receitas/Rendimentos")

        # PF -> PicPay top-up (internal).
        ctx.add(pf, d(9), -50_000, "Pix enviado - PicPay", INTERNAL_TRANSFER, internal=True)
        ctx.add(picpay, d(9), 50_000, "Pix recebido - Inter", INTERNAL_TRANSFER, internal=True)

        # Credit card purchases.
        card_total = 0

        def buy(day: int, cents: int, desc: str, cat: str, provider: str | None = None) -> None:
            nonlocal card_total
            if d(day) <= today:
                card_total += cents
            ctx.add(card, d(day), -cents, desc, cat, provider)

        buy(3, rng.randint(10_500, 11_500), "Claude.ai subscription", "Assinaturas/IA", "Services")
        buy(4, rng.randint(10_000, 11_000), "OpenAI ChatGPT", "Assinaturas/IA", "Services")
        buy(7, 4_490, "Streaming de vídeo", "Assinaturas/Streaming", "Entertainment")
        buy(7, 2_190, "Streaming de música", "Assinaturas/Streaming", "Entertainment")
        for _ in range(rng.randint(6, 10)):
            buy(
                rng.randint(1, 28),
                rng.randint(3_500, 9_000),
                "iFood",
                "Alimentação/Delivery",
                "Food delivery",
            )
        for week in range(4):
            buy(
                2 + week * 7,
                rng.randint(15_000, 32_000),
                "Supermercado Exemplo",
                "Alimentação/Mercado",
                "Groceries",
            )
        buy(
            rng.randint(1, 28),
            rng.randint(20_000, 28_000),
            "Posto Exemplo",
            "Transporte/Combustível",
            "Gas stations",
        )
        buy(
            rng.randint(1, 28),
            rng.randint(3_000, 12_000),
            "Farmácia Exemplo",
            "Saúde/Farmácia",
            "Pharmacy",
        )
        buy(rng.randint(1, 28), rng.randint(5_000, 20_000), "Loja Online Exemplo", UNCATEGORIZED)

        # Card bill paid from PF checking: a transfer-kind category, not spending.
        if card_total:
            ctx.add(pf, d(20), -card_total, "Pagamento fatura cartão", CARD_BILL_PAYMENT)

        # PicPay small spending.
        ctx.add(
            picpay,
            d(rng.randint(10, 25)),
            -rng.randint(1_500, 4_000),
            "Padaria Exemplo",
            "Alimentação/Restaurantes",
        )
        ctx.add(
            picpay,
            d(rng.randint(10, 25)),
            -rng.randint(4_000, 7_000),
            "iFood",
            "Alimentação/Delivery",
            "Food delivery",
        )

    session.flush()
    return ctx.seq
