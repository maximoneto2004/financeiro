import json
from datetime import date
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import clock
from app.config import Settings
from app.modules import SeedOptions
from app.modules.finance import report as finance_report
from app.modules.finance.seed import seed
from app.reports import api as reports_api
from app.reports import service
from app.reports.blocks import ReportKind
from app.reports.pdf import clean
from app.reports.whatsapp import WhatsAppError, normalize_number, send_document

TODAY = date(2026, 12, 7)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(_env_file=None, reports_dir=str(tmp_path / "reports"))


@pytest.fixture
def demo(session: Session, monkeypatch: pytest.MonkeyPatch) -> Session:
    monkeypatch.setattr(clock, "today", lambda: TODAY)
    monkeypatch.setattr(finance_report, "usd_brl", lambda _session: None)  # no network
    seed(session, SeedOptions(demo=True))
    session.commit()
    return session


def test_period_for(settings: Settings) -> None:
    daily = service.period_for(ReportKind.DAILY, TODAY, settings)
    assert (daily.start, daily.end) == (TODAY, date(2026, 12, 8))
    weekly = service.period_for(ReportKind.WEEKLY, TODAY, settings)
    assert (weekly.start, weekly.end) == (date(2026, 12, 1), date(2026, 12, 8))
    monthly = service.period_for(ReportKind.MONTHLY, date(2026, 12, 1), settings)
    assert (monthly.start, monthly.end) == (date(2026, 11, 1), date(2026, 12, 1))
    assert service.subtitle(monthly) == "Novembro de 2026"
    so_far = service.period_for(ReportKind.MONTHLY, TODAY, settings)
    assert (so_far.start, so_far.end) == (date(2026, 12, 1), date(2026, 12, 8))


@pytest.mark.parametrize("kind", list(ReportKind))
def test_each_report_has_its_own_content(
    demo: Session, settings: Settings, kind: ReportKind
) -> None:
    ctx = service.period_for(kind, TODAY, settings)
    titles = [s.title for s in service.build_sections(demo, settings, ctx)]
    expected = {
        ReportKind.DAILY: "Movimentações do dia",
        ReportKind.WEEKLY: "Cobranças previstas para a próxima semana",
        ReportKind.MONTHLY: "Patrimônio e metas",
    }[kind]
    assert expected in titles
    filename, content = service.build_pdf(demo, settings, ctx)
    assert content.startswith(b"%PDF") and len(content) > 1500
    assert filename == f"{kind.value}-{ctx.start.isoformat()}.pdf"


def test_generate_saves_without_whatsapp(demo: Session, settings: Settings) -> None:
    run = service.generate(demo, settings, ReportKind.DAILY)
    assert run.status == "saved" and run.sent_at is None
    path = service.report_path(settings, run)
    assert path is not None and path.read_bytes().startswith(b"%PDF")


def test_whatsapp_send(settings: Settings) -> None:
    configured = settings.model_copy(
        update={
            "uazapi_base_url": "https://exemplo.uazapi.test/",
            "uazapi_token": __import__("pydantic").SecretStr("tok-123"),
            "whatsapp_report_number": "(85) 99999-0000",
        }
    )
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["token"] = request.headers.get("token")
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"messageid": "abc"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert send_document(configured, b"%PDF-1.4", "daily.pdf", "Relatório", client) == "abc"
    body = seen["body"]
    assert isinstance(body, dict)
    assert seen["url"] == "https://exemplo.uazapi.test/send/media"
    assert seen["token"] == "tok-123"
    assert body["number"] == "5585999990000"
    assert body["type"] == "document" and body["docName"] == "daily.pdf"
    assert str(body["file"]).startswith("data:application/pdf;base64,")

    failing = httpx.Client(
        transport=httpx.MockTransport(lambda r: httpx.Response(401, text="bad tok-123"))
    )
    with pytest.raises(WhatsAppError) as err:
        send_document(configured, b"%PDF", "x.pdf", "x", failing)
    assert "tok-123" not in str(err.value)


def test_normalize_number_and_clean() -> None:
    assert normalize_number("+55 (85) 99999-0000") == "5585999990000"
    assert normalize_number("85999990000") == "5585999990000"
    assert clean("Alimentação \u203a Delivery — ok…") == "Alimentação > Delivery - ok..."
    assert clean("🚀 metas") == " metas"


def test_reports_api(
    client: TestClient, demo: Session, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(reports_api, "get_settings", lambda: settings)
    preview = client.get("/api/reports/preview/weekly")
    assert preview.status_code == 200 and preview.content.startswith(b"%PDF")
    run = client.post("/api/reports/monthly", json={"send": False}).json()
    assert run["status"] == "saved" and run["has_file"]
    info = client.get("/api/reports").json()
    assert info["whatsapp_configured"] is False
    assert [r["id"] for r in info["runs"]] == [run["id"]]
    pdf = client.get(f"/api/reports/{run['id']}/pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")


def test_report_text_helpers() -> None:
    from app.modules.finance.models import AccountType
    from app.modules.finance.report import account_label, short_names

    assert account_label("Banco Inter", AccountType.CREDIT_CARD) == "Inter · cartão"
    assert short_names("Pix enviado - Maria Silva Souza") == "Pix enviado - Maria S. S."
    assert short_names("Pix enviado - Loja 123 Ltda") == "Pix enviado - Loja 123 Ltda"
    assert short_names("PIX ENVIADO JOAO DA SILVA COM SALDO") == "PIX ENVIADO JOAO S."
    assert short_names("Pix enviado - Companhia Docas do Ceara") == (
        "Pix enviado - Companhia Docas do Ceara"
    )
    assert short_names("PIX ENVIADO SORTE MAIS BET") == "PIX ENVIADO SORTE MAIS BET"
    assert short_names("PIX ENVIADO IFOOD.COM AGENCIA") == "PIX ENVIADO IFOOD.COM AGENCIA"
    assert short_names("Mercado Exemplo") == "Mercado Exemplo"


def test_weekly_report_opens_with_score_alerts_and_highlights() -> None:
    from app.reports.blocks import Metric, Metrics, Note, ReportContext, ReportKind, Score, Section
    from app.reports.service import _overview

    ctx = ReportContext(ReportKind.WEEKLY, date(2026, 12, 1), date(2026, 12, 8), date(2026, 12, 7))
    names = {"finance": "Finanças", "training": "Treino"}
    finance = Section(
        "Resumo",
        [
            Metrics([Metric("Gastos", "R$ 10,00", highlight=True, score=90)]),
            Note("Mercado estourou o orçamento.", "bad", alert=True),
            Note("Delivery em 85%.", "warning", alert=True),
        ],
        "finance",
    )
    training = Section(
        "Treino", [Metrics([Metric("Treinos", "1", highlight=True, score=30)])], "training"
    )
    out = _overview([finance, training], ctx, names, previous=50)
    assert [s.title for s in out[:3]] == ["Nota da semana", "Atenção", "Destaques da semana"]
    score = out[0].blocks[0]
    assert isinstance(score, Score) and score.value == 60 and score.previous == 50
    assert "Melhor: Finanças" in score.summary and "Para cuidar: Treino" in score.summary
    alerts = out[1].blocks
    assert isinstance(alerts[0], Note) and alerts[0].tone == "bad"
    resumo = next(s for s in out if s.title == "Resumo")
    assert not any(isinstance(b, Note) for b in resumo.blocks)  # alerts are said only once
    third = out[2].blocks[0]
    assert isinstance(third, Metrics) and [m.label for m in third.items] == ["Gastos", "Treinos"]
    # a single module without scores or alerts gets nothing extra
    plain = Section("Resumo", [Metrics([Metric("Gastos", "R$ 1", highlight=True)])], "finance")
    assert _overview([plain], ctx, names, None) == [plain]
