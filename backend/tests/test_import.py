import base64
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import clock
from app.modules.finance.defaults import (
    category_paths,
    ensure_default_categories,
    ensure_default_rules,
)
from app.modules.finance.importer import parse_amount, parse_csv, parse_ofx
from app.modules.finance.models import Account, OwnerType, Source, Transaction
from app.modules.finance.recurring import detect_recurring, merchant_key

OFX = """OFXHEADER:100
DATA:OFXSGML
<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><BANKACCTFROM><BANKID>0001<ACCTID>12345-6
</BANKACCTFROM><BANKTRANLIST>
<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20261103120000[-3:BRT]<TRNAMT>-45.90<FITID>A1
<NAME>PADARIA EXEMPLO<MEMO>Compra no debito
</STMTTRN>
<STMTTRN><TRNTYPE>CREDIT<DTPOSTED>20261105<TRNAMT>1500.00<FITID>A2<MEMO>Pix recebido Cliente
</STMTTRN>
</BANKTRANLIST></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>"""

CSV = """Extrato Conta Corrente
Conta;12345
Data Lançamento;Histórico;Descrição;Valor;Saldo
03/11/2026;Compra;MERCADO EXEMPLO;-1.234,56;100,00
03/11/2026;Compra;MERCADO EXEMPLO;-1.234,56;100,00
05/11/2026;Pix;Pix recebido Fulano;2.000,00;2.100,00
"""


@pytest.fixture
def account(session: Session) -> Account:
    ensure_default_categories(session)
    ensure_default_rules(session)
    acc = Account(
        external_id="acc-imp",
        institution="Banco X",
        name="Conta",
        type="checking",
        owner_type=OwnerType.PJ,
        source=Source.MANUAL,
    )
    session.add(acc)
    session.commit()
    return acc


def _b64(text: str, encoding: str = "utf-8") -> str:
    return base64.b64encode(text.encode(encoding)).decode()


def test_parse_amount() -> None:
    assert parse_amount("-1.234,56") == -123456
    assert parse_amount("1,234.56") == 123456
    assert parse_amount("R$ 10,00") == 1000
    assert parse_amount("(10,00)") == -1000
    assert parse_amount("-45.90") == -4590


def test_parse_ofx() -> None:
    parsed = parse_ofx(OFX)
    assert [(r.date, r.amount_cents) for r in parsed.rows] == [
        (date(2026, 11, 3), -4590),
        (date(2026, 11, 5), 150000),
    ]
    assert parsed.rows[0].description == "PADARIA EXEMPLO - Compra no debito"
    assert parsed.rows[0].external_id == "ofx-12345-6-A1"


def test_parse_csv_finds_header_and_keeps_identical_rows() -> None:
    parsed = parse_csv(CSV)
    assert parsed.mapping["date"] == "Data Lançamento"
    assert parsed.mapping["amount"] == "Valor"
    assert len(parsed.rows) == 3
    assert parsed.rows[0].external_id != parsed.rows[1].external_id


def test_import_preview_commit_and_dedupe(client: TestClient, account: Account) -> None:
    body = {
        "account_id": account.id,
        "filename": "extrato.csv",
        "content_base64": _b64(CSV, "cp1252"),
    }
    preview = client.post("/api/finance/import/preview", json=body).json()
    assert preview["format"] == "csv" and preview["new"] == 3
    assert client.post("/api/finance/import/commit", json=body).json() == {
        "created": 3,
        "skipped": 0,
    }
    again = client.post("/api/finance/import/preview", json=body).json()
    assert again["duplicates"] == 3 and again["new"] == 0
    assert client.post("/api/finance/import/commit", json=body).json()["created"] == 0


def test_possible_duplicate_from_other_source(
    client: TestClient, session: Session, account: Account
) -> None:
    session.add(
        Transaction(
            external_id="pluggy-x",
            account_id=account.id,
            date=date(2026, 11, 3),
            amount_cents=-4590,
            description="PADARIA EXEMPLO LTDA",
            source=Source.PLUGGY,
        )
    )
    session.commit()
    body = {"account_id": account.id, "filename": "a.ofx", "content_base64": _b64(OFX)}
    preview = client.post("/api/finance/import/preview", json=body).json()
    assert [r["status"] for r in preview["rows"]] == ["possible_duplicate", "new"]
    assert client.post("/api/finance/import/commit", json=body).json()["created"] == 1


def test_manual_account_and_transaction(client: TestClient, account: Account) -> None:
    acc = client.post(
        "/api/finance/accounts",
        json={"name": "Conta PJ", "institution": "Banco Inter", "owner_type": "PJ"},
    ).json()
    assert acc["source"] == "manual"
    tx = client.post(
        "/api/finance/transactions",
        json={
            "account_id": acc["id"],
            "date": "2026-11-10",
            "amount_cents": -2990,
            "description": "ANTHROPIC CLAUDE",
        },
    ).json()
    assert tx["category_id"] is not None
    assert client.delete(f"/api/finance/transactions/{tx['id']}").status_code == 204


def test_merchant_key() -> None:
    assert merchant_key("ANTHROPIC* CLAUDE.AI SUBSCRIPTION 8812") == "anthropic claude ai"
    assert merchant_key("Compra cartao NETFLIX.COM 1234") == "netflix"


def test_detects_monthly_subscriptions(
    client: TestClient, session: Session, account: Account, monkeypatch: pytest.MonkeyPatch
) -> None:
    today = date(2026, 12, 5)
    monkeypatch.setattr(clock, "today", lambda: today)
    paths = category_paths(session)
    rows = []
    for i in range(4):
        day = date(2026, 8 + i, 3)
        rows.append(("ANTHROPIC* CLAUDE.AI", -11000 - i * 300, day))  # USD price moves with FX
        rows.append(("NETFLIX.COM", -5590, day + timedelta(days=1)))
    for i, cents in enumerate([-3500, -8900, -2200, -6100]):  # delivery: irregular
        rows.append(("IFD*IFOOD", cents, date(2026, 11, 1) + timedelta(days=i * 3)))
    for n, (desc, cents, day) in enumerate(rows):
        session.add(
            Transaction(
                external_id=f"r{n}",
                account_id=account.id,
                date=day,
                amount_cents=cents,
                description=desc,
                source=Source.MANUAL,
                category_id=paths["A categorizar"],
            )
        )
    session.commit()
    charges = {c.key: c for c in detect_recurring(session)}
    assert set(charges) == {"anthropic claude ai", "netflix"}
    claude = charges["anthropic claude ai"]
    assert claude.is_ai and claude.active and claude.cadence == "monthly"
    assert claude.next_date == date(2026, 12, 3)
    assert not charges["netflix"].is_ai

    data = client.get("/api/finance/recurring").json()
    assert data["ai_monthly_cents"] == claude.monthly_cents
    client.patch("/api/finance/recurring/netflix", json={"ignored": True})
    data = client.get("/api/finance/recurring").json()
    assert data["monthly_cents"] == claude.monthly_cents
    assert data["annual_cents"] == claude.monthly_cents * 12
