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
    assert merchant_key("ANTHROPIC* CLAUDE.AI SUBSCRIPTION 8812") == "anthropic"
    assert merchant_key("Anthropic San Francisco") == "anthropic"
    assert merchant_key("OPENAI *CHATGPT SUBSCR") == "openai"
    assert merchant_key("Compra cartao NETFLIX.COM 1234") == "netflix"
    assert merchant_key("APPLECOMBILL BRA") == "apple"
    assert merchant_key("EBN *HELPHBOMAXCOM CURITIBA BRA") == "hbo max"
    assert merchant_key("PPRO*ADOBESYSTEMS") == "adobe"
    assert merchant_key("APPLE.COM/BILL") == "apple"
    assert merchant_key("EBN*FERRAMENTA XYZ NLD") == merchant_key("DM *FERRAMENTA XYZ")
    assert merchant_key("PADARIA EXEMPLO SAO PAULO BR") == "padaria exemplo"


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
    assert set(charges) == {"anthropic", "netflix"}
    claude = charges["anthropic"]
    assert claude.is_ai and claude.active and claude.cadence == "monthly"
    assert claude.next_date == date(2026, 12, 3)
    assert not charges["netflix"].is_ai

    data = client.get("/api/finance/recurring").json()
    ai = data["ai_tools"]
    assert [t["key"] for t in ai] == ["anthropic"]
    assert data["ai_monthly_cents"] == ai[0]["monthly_cents"] > 0
    client.patch("/api/finance/recurring/netflix", json={"ignored": True})
    data = client.get("/api/finance/recurring").json()
    assert data["monthly_cents"] == data["ai_monthly_cents"]
    assert data["annual_cents"] == data["monthly_cents"] * 12


def test_usage_billed_ai_and_price_bands(
    session: Session, account: Account, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.modules.finance.recurring import ai_spending

    monkeypatch.setattr(clock, "today", lambda: date(2026, 12, 20))
    rows = [
        # API credits: several charges a month, irregular days and amounts.
        ("OPENAI SAN FRANCISCO", -5000, date(2026, 9, 2)),
        ("OPENAI SAN FRANCISCO", -12000, date(2026, 9, 25)),
        ("OPENAI SAN FRANCISCO", -9000, date(2026, 10, 14)),
        ("OPENAI SAN FRANCISCO", -8000, date(2026, 11, 3)),
        ("OPENAI SAN FRANCISCO", -10000, date(2026, 12, 9)),
    ]
    for month in (8, 9, 10, 11):  # two Apple subscriptions on the same merchant
        rows.append(("APPLE.COM/BILL", -1990, date(2026, month, 5)))
        rows.append(("APPLECOMBILL BRA", -5490, date(2026, month, 18)))
    paths = category_paths(session)
    for n, (desc, cents, day) in enumerate(rows):
        session.add(
            Transaction(
                external_id=f"u{n}",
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
    assert "openai" in charges and charges["openai"].is_ai  # >= 3 of the last 4 months
    assert {"apple #20", "apple #55"} <= set(charges)
    tools = ai_spending(session)
    assert tools[0].key == "openai" and tools[0].charges == 4  # last 90 days
    assert dict(tools[0].months)["2026-09"] == 17000


def test_plan_change_is_one_charge(
    session: Session, account: Account, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.modules.finance.recurring import _pretty

    monkeypatch.setattr(clock, "today", lambda: date(2026, 12, 20))
    paths = category_paths(session)
    prices = [(9, -11091), (10, -11091), (11, -2190)]
    for n, (month, cents) in enumerate(prices):
        session.add(
            Transaction(
                external_id=f"adobe{n}",
                account_id=account.id,
                date=date(2026, month, 10),
                amount_cents=cents,
                description="PPRO*ADOBESYSTEMS",
                source=Source.MANUAL,
                category_id=paths["A categorizar"],
            )
        )
    session.commit()
    adobe = [c for c in detect_recurring(session) if c.key.startswith("adobe")]
    assert len(adobe) == 1 and adobe[0].monthly_cents == 2190 and adobe[0].name == "Adobe"
    assert adobe[0].active_on(date(2026, 11, 30)) and not adobe[0].active_on(date(2026, 8, 1))
    assert _pretty("Pg Br Did Telefonia Campinas Bra") == "Did Telefonia"
