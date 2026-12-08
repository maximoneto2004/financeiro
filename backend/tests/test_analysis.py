from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import clock
from app.api.deps import OwnerFilter
from app.modules.finance.analysis import analyze, income_source, payer_name
from app.modules.finance.defaults import category_paths, ensure_default_categories
from app.modules.finance.models import Account, AccountType, OwnerType, Source, Transaction

TODAY = date(2026, 12, 20)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clock, "today", lambda: TODAY)


def _account(session: Session, key: str, owner: OwnerType) -> Account:
    acc = Account(
        external_id=key,
        institution="Banco Inter",
        name=key,
        type=AccountType.CHECKING,
        owner_type=owner,
        source=Source.MANUAL,
    )
    session.add(acc)
    session.flush()
    return acc


def _tx(
    session: Session,
    acc: Account,
    day: date,
    cents: int,
    desc: str,
    cat: str | None = None,
    internal: bool = False,
) -> None:
    paths = category_paths(session)
    session.add(
        Transaction(
            external_id=f"{acc.external_id}-{day}-{desc}-{cents}",
            account_id=acc.id,
            date=day,
            amount_cents=cents,
            description=desc,
            category_id=paths[cat] if cat else None,
            source=Source.MANUAL,
            is_internal_transfer=internal,
        )
    )


@pytest.fixture
def data(session: Session) -> None:
    ensure_default_categories(session)
    pf = _account(session, "pf", OwnerType.PF)
    pj = _account(session, "pj", OwnerType.PJ)
    # previous month
    _tx(session, pf, date(2026, 11, 5), -20_000, "IFOOD *Pizza", "Alimentação/Delivery")
    _tx(session, pf, date(2026, 11, 10), -50_000, "Mercado Bom Preço", "Alimentação/Mercado")
    # this month
    _tx(session, pj, date(2026, 12, 1), 1_000_000, "Remessa Wise Ltda", "Receitas/Clientes PJ")
    _tx(session, pf, date(2026, 12, 3), 30_000, "Pix recebido - Maria Souza")
    _tx(session, pf, date(2026, 12, 4), 5_000, "Estorno compra")
    _tx(session, pf, date(2026, 12, 5), -40_000, "IFOOD *Burger", "Alimentação/Delivery")
    _tx(session, pf, date(2026, 12, 6), -60_000, "Mercado Bom Preço", "Alimentação/Mercado")
    _tx(session, pf, date(2026, 12, 7), -100_000, "Aluguel", "Moradia/Aluguel")
    _tx(session, pf, date(2026, 12, 8), -10_000, "Loja Nova")
    # money moved between own accounts: never counted
    _tx(session, pj, date(2026, 12, 2), -500_000, "Pix enviado", internal=True)
    _tx(session, pf, date(2026, 12, 2), 500_000, "Pix recebido", internal=True)
    _tx(session, pf, date(2026, 12, 9), -80_000, "Pagamento fatura", "Pagamento de fatura")
    session.flush()


def test_income_source_classification() -> None:
    assert income_source("Rendimento CDB", None) == "Rendimentos"
    assert income_source("PIX RECEBIDO JOAO", None) == "Pix recebidos"
    assert income_source("Remessa Wise", None) == "Exterior / câmbio"
    assert income_source("Qualquer coisa", None) == "Outras entradas"
    assert payer_name("Pix recebido - Maria Souza") == "Maria Souza"


def test_analysis_consolidates_without_internal(session: Session, data: None) -> None:
    a = analyze(session, OwnerFilter.ALL, 2026, 12, TODAY)
    assert a.income_cents == 1_035_000
    assert a.expense_cents == 210_000
    assert a.previous_expense_cents == 70_000
    labels = {s.label: s.cents for s in a.income_sources}
    assert labels["Pix recebidos"] == 30_000
    assert labels["Estornos e reembolsos"] == 5_000
    assert sum(labels.values()) == a.income_cents

    food = next(e for e in a.expenses if e.label == "Alimentação")
    assert food.cents == 100_000 and food.previous_cents == 70_000
    assert {c.label for c in food.children} == {"Delivery", "Mercado"}
    assert sum(e.cents for e in a.expenses) == a.expense_cents

    assert len(a.days) == 31 and a.days[6].expense_cents == 100_000
    assert len(a.weekdays) == 7
    loja = next(m for m in a.merchants if "Loja" in m.name)
    assert loja.new
    assert not next(m for m in a.merchants if "Mercado" in m.name).new
    assert a.trend_months[-1] == "2026-12" and len(a.trend_months) == 6
    assert a.savings_rate is not None and a.savings_rate > 0.7
    assert any("guardou" in i.text for i in a.insights)


def test_analysis_owner_filter(session: Session, data: None) -> None:
    a = analyze(session, OwnerFilter.PJ, 2026, 12, TODAY)
    assert a.income_cents == 1_000_000 and a.expense_cents == 0


def test_analysis_endpoint(client: TestClient, session: Session, data: None) -> None:
    session.commit()
    body = client.get("/api/finance/analysis", params={"month": "2026-12"}).json()
    assert body["income_cents"] == 1_035_000
    assert body["expenses"][0]["children"]
    assert body["insights"]
