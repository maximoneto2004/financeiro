from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import clock
from app.api.deps import OwnerFilter
from app.config import get_settings
from app.modules.finance.analysis import analyze, counterparty, income_source, payer_name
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
    assert payer_name("Pix recebido - Maria Souza") == "Maria S."
    assert payer_name("PIX RECEBIDO 123.456.789-00 JOAO DA SILVA") == "Joao S."
    assert payer_name("Pix recebido On Line") == "Sem identificação"
    assert payer_name("Pix recebido") == "Sem identificação"
    assert counterparty("Pix enviado - Ana Paula Lima com saldo") == ("Ana Paula Lima", True)
    assert counterparty("Mercado Bom Preço") is None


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


def test_own_pix_card_refund_and_later_entries(
    session: Session, data: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OWNER_NAMES", "Fulano Teste")
    get_settings.cache_clear()
    pf = session.query(Account).filter_by(external_id="pf").one()
    card = Account(
        external_id="card",
        institution="Banco Inter",
        name="card",
        type=AccountType.CREDIT_CARD,
        owner_type=OwnerType.PF,
        source=Source.MANUAL,
    )
    session.add(card)
    session.flush()
    _tx(session, pf, date(2026, 12, 10), 200_000, "Pix recebido - 12.345.678/0001-90 FULANO TESTE")
    _tx(session, card, date(2026, 12, 11), 412, "Credito na fatura")
    _tx(session, pf, date(2026, 12, 25), -30_000, "Parcela 2/3 Loja", "Compras")
    _tx(session, pf, date(2026, 12, 12), -5_000, "Pix enviado - Ana Paula Lima com saldo")
    session.flush()
    try:
        a = analyze(session, OwnerFilter.ALL, 2026, 12, TODAY)
    finally:
        get_settings.cache_clear()
    sources = {s.label: s.cents for s in a.income_sources}
    assert sources["Do próprio titular"] == 200_000
    assert sources["Estornos e reembolsos"] == 5_000 + 412
    assert a.scheduled_expense_cents == 30_000 and a.expense_cents == 215_000
    assert a.through == TODAY
    ana = next(m for m in a.merchants if m.person)
    assert ana.name == "Ana L."
    assert any("vieram de você mesmo" in i.text for i in a.insights)
    assert any("Até agora" in i.text for i in a.insights)


def test_analysis_owner_filter(session: Session, data: None) -> None:
    a = analyze(session, OwnerFilter.PJ, 2026, 12, TODAY)
    assert a.income_cents == 1_000_000 and a.expense_cents == 0


def test_analysis_endpoint(client: TestClient, session: Session, data: None) -> None:
    session.commit()
    body = client.get("/api/finance/analysis", params={"month": "2026-12"}).json()
    assert body["income_cents"] == 1_035_000
    assert body["expenses"][0]["children"]
    assert body["insights"]


def test_card_payment_credit_is_bill_payment_and_names() -> None:
    from app.modules.agenda.report import short_title
    from app.modules.finance.analysis import display_name, title_pt
    from app.modules.finance.categorize import is_bill_payment

    assert is_bill_payment("PAGAMENTO ON LINE", is_card=True, amount_cents=269_600)
    assert not is_bill_payment("AJUSTE A CREDITO", is_card=True, amount_cents=412)
    assert not is_bill_payment("Devolução de recebimento", is_card=True, amount_cents=5_000)
    assert title_pt("PADARIA SAO JOSE II") == "Padaria Sao Jose II"
    assert title_pt("COMERCIO DE ALIMENTOS") == "Comercio de Alimentos"
    assert display_name("MERCADINHO BOM JESUS") == "Mercadinho Bom Jesus"
    assert display_name("Pix enviado - Maria da Silva") == "Pix para Maria S."
    assert short_title("Reunião com João Pedro Silva") == "Reunião com João S."
    assert short_title("Copa do Mundo") == "Copa do Mundo"
