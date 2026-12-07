"""Optional integrations: AI suggestions, Inter PJ statement and the read-only MCP server."""

import json
from datetime import date
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app import ai, clock
from app.config import Settings
from app.modules.finance import ai_api, inter
from app.modules.finance.defaults import (
    UNCATEGORIZED,
    category_paths,
    ensure_default_categories,
    ensure_default_rules,
)
from app.modules.finance.models import (
    Account,
    CategorySource,
    OwnerType,
    Source,
    Transaction,
)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clock, "today", lambda: date(2026, 12, 7))


@pytest.fixture
def db(session: Session) -> Session:
    ensure_default_categories(session)
    ensure_default_rules(session)
    session.commit()
    return session


def _settings(**values: Any) -> Settings:
    return Settings(_env_file=None, scheduler_enabled=False, **values)


# -- AI provider ------------------------------------------------------------------------------


def test_provider_choice() -> None:
    assert ai.provider(_settings()).name == "ollama"  # type: ignore[union-attr]
    assert ai.provider(_settings(ai_provider="off")) is None
    chosen = ai.provider(_settings(anthropic_api_key=SecretStr("k")))
    assert chosen is not None and chosen.name == "anthropic" and not chosen.local
    openai_key = SecretStr("k")
    assert ai.provider(_settings(openai_api_key=openai_key)).name == "ollama"  # type: ignore[union-attr]
    chosen = ai.provider(_settings(openai_api_key=openai_key, openai_model="m"))
    assert chosen is not None and chosen.name == "openai"


def test_ollama_json_call() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"message": {"content": '{"ok": true}'}})

    http = httpx.Client(transport=httpx.MockTransport(handler))
    answer = ai.complete_json(_settings(), "sys", "hi", {"type": "object"}, http=http)
    assert answer == {"ok": True}
    assert seen["url"].endswith("/api/chat") and seen["body"]["format"] == {"type": "object"}


def test_ollama_missing_model_is_explained() -> None:
    http = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(404)))
    with pytest.raises(ai.AIUnavailable, match="ollama pull"):
        ai.complete_json(_settings(), "sys", "hi", {}, http=http)


def test_suggest_and_accept_categories(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = category_paths(db)
    acc = Account(
        external_id="a",
        institution="Banco",
        name="Conta",
        type="checking",
        owner_type=OwnerType.PF,
        source=Source.MANUAL,
    )
    db.add(acc)
    db.flush()
    tx = Transaction(
        external_id="t1",
        account_id=acc.id,
        date=date(2026, 12, 1),
        amount_cents=-4590,
        description="PADARIA EXEMPLO",
        source=Source.MANUAL,
        category_id=paths[UNCATEGORIZED],
    )
    db.add(tx)
    db.commit()

    def fake(settings: Settings, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        assert "PADARIA EXEMPLO" in prompt and "Transferência interna" not in prompt
        return {
            "items": [
                {"id": tx.id, "category": "Alimentação", "confidence": 0.9},
                {"id": tx.id, "category": "Inventada", "confidence": 1},
            ]
        }

    monkeypatch.setattr(ai_api, "complete_json", fake)
    data = client.post("/api/finance/ai/suggest-categories", json={"limit": 50}).json()
    assert [s["category_path"] for s in data["suggestions"]] == ["Alimentação"]
    item = {"transaction_id": tx.id, "category_id": data["suggestions"][0]["category_id"]}
    assert client.post("/api/finance/ai/accept", json={"items": [item]}).json() == {"updated": 1}
    db.expire_all()
    saved = db.get(Transaction, tx.id)
    assert saved is not None and saved.category_source == CategorySource.USER


# -- Inter PJ ---------------------------------------------------------------------------------


def _inter_settings() -> Settings:
    return _settings(
        inter_client_id="id",
        inter_client_secret=SecretStr("secret"),
        inter_cert_path="cert.crt",
        inter_key_path="key.key",
        inter_account_number="123",
    )


def test_inter_statement_sync(db: Session) -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.path == "/oauth/v2/token":
            assert b"extrato.read" in request.content
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
        assert request.headers["authorization"] == "Bearer tok"
        page = int(request.url.params["pagina"])
        rows = [
            {
                "idTransacao": f"x{page}",
                "dataEntrada": "2026-12-02",
                "tipoOperacao": "D" if page == 0 else "C",
                "valor": "150.25",
                "titulo": "Pix enviado",
                "descricao": "Cliente Exemplo",
            }
        ]
        return httpx.Response(200, json={"totalPaginas": 2, "transacoes": rows})

    settings = _inter_settings()
    http = httpx.Client(base_url="https://inter.test", transport=httpx.MockTransport(handler))
    client = inter.InterClient(settings, http=http)
    assert inter.run_inter_sync(db, settings, client) > 0
    rows = db.scalars(select(Transaction).order_by(Transaction.amount_cents)).all()
    assert rows[0].amount_cents == -15025 and rows[0].description == "Pix enviado - Cliente Exemplo"
    assert rows[0].account.owner_type == OwnerType.PJ
    before = len(rows)
    assert inter.run_inter_sync(db, settings, inter.InterClient(settings, http=http)) == 0
    assert len(db.scalars(select(Transaction)).all()) == before
    assert inter.last_run(db) == {"at": inter.last_run(db)["at"], "new": 0, "error": None}  # type: ignore[index]


def test_inter_auth_error_is_recorded(db: Session) -> None:
    http = httpx.Client(
        base_url="https://inter.test", transport=httpx.MockTransport(lambda r: httpx.Response(401))
    )
    settings = _inter_settings()
    with pytest.raises(inter.InterError):
        inter.run_inter_sync(db, settings, inter.InterClient(settings, http=http))
    last = inter.last_run(db)
    assert last is not None and "autenticação" in last["error"]


def test_inter_endpoint_without_config(client: TestClient) -> None:
    assert client.get("/api/finance/sync/inter").json()["configured"] in (True, False)


# -- MCP --------------------------------------------------------------------------------------


def test_mcp_tools_read_data(
    db: Session, session_factory: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    from app import mcp_server

    monkeypatch.setattr(mcp_server, "SessionLocal", session_factory)
    assert any(m["key"] == "finance" for m in mcp_server.hub_modules())
    summary = mcp_server.finance_month_summary("2026-12")
    assert isinstance(summary, dict)
    assert isinstance(mcp_server.finance_transactions(), list | dict)
    assert isinstance(mcp_server.finance_subscriptions(), dict)
    assert isinstance(mcp_server.finance_net_worth(), dict)
