from collections.abc import Callable
from datetime import UTC, date, datetime

import pytest
from pydantic import SecretStr
from sqlalchemy.orm import Session

from app.config import Settings
from app.modules.finance.defaults import category_paths, ensure_default_categories
from app.modules.finance.models import (
    Account,
    AccountType,
    OwnerType,
    PluggyItemState,
    Source,
    Transaction,
)
from app.reports import jobs, service
from app.reports.blocks import ReportKind

TODAY = date(2026, 12, 22)  # a Tuesday
Add = Callable[..., None]


@pytest.fixture
def account(session: Session) -> Account:
    ensure_default_categories(session)
    acc = Account(
        external_id="acc",
        institution="Banco X",
        name="Conta",
        type=AccountType.CHECKING,
        owner_type=OwnerType.PF,
        source=Source.PLUGGY,
        provider_item_id="item-1",
    )
    session.add(acc)
    session.flush()
    return acc


@pytest.fixture
def add(session: Session, account: Account) -> Add:
    paths = category_paths(session)
    count = iter(range(1000))

    def _add(day: date, cents: int, cat: str = "Mercado", internal: bool = False) -> None:
        session.add(
            Transaction(
                external_id=f"tx-{next(count)}",
                account_id=account.id,
                date=day,
                amount_cents=cents,
                description="Compra",
                category_id=next(v for k, v in paths.items() if k.split("/")[-1] == cat),
                source=Source.PLUGGY,
                is_internal_transfer=internal,
            )
        )
        session.flush()

    return _add


def synced(session: Session, at: datetime, refreshed: datetime | None = None) -> None:
    session.add(PluggyItemState(item_id="item-1", last_synced_at=at, last_updated_at=refreshed))
    session.flush()


def message(session: Session, kind: ReportKind, ref: date = TODAY) -> str:
    settings = Settings(_env_file=None, modules="finance")
    return service.build_message(session, settings, service.period_for(kind, ref, settings))


def test_daily_compares_today_when_the_day_is_covered(session: Session, add: Add) -> None:
    add(TODAY, -8000)
    add(date(2026, 12, 21), -10000)
    add(TODAY, -500000, internal=True)  # own transfers are not spending
    add(TODAY, -300000, "Pagamento de fatura")
    text = message(session, ReportKind.DAILY)
    assert text.startswith("*Relatório do dia* · Terça, 22/12/2026\n\n")
    assert "📉 Hoje você gastou R$ 80,00, *20% a menos* que ontem (R$ 100,00)." in text
    assert "até agora" not in text


@pytest.mark.parametrize(
    ("synced_at", "refreshed_at"),
    [
        (datetime(2026, 12, 23, 0, tzinfo=UTC), None),  # 21h local, refresh time unknown
        (datetime(2026, 12, 23, 0, tzinfo=UTC), datetime(2026, 12, 22, 10, tzinfo=UTC)),
    ],
)
def test_daily_uses_the_last_covered_day(
    session: Session, add: Add, synced_at: datetime, refreshed_at: datetime | None
) -> None:
    synced(session, synced_at, refreshed_at)
    add(TODAY, -1000)
    add(date(2026, 12, 21), -15000)
    add(date(2026, 12, 20), -10000)
    text = message(session, ReportKind.DAILY)
    assert "📈 Ontem você gastou R$ 150,00, *50% a mais* que anteontem (R$ 100,00)." in text
    assert "Hoje, até agora: R$ 10,00" in text


def test_daily_counts_today_after_an_evening_refresh(session: Session, add: Add) -> None:
    night = datetime(2026, 12, 23, 0, tzinfo=UTC)  # 21h local
    synced(session, night, datetime(2026, 12, 22, 23, 30, tzinfo=UTC))
    add(TODAY, -1000)
    assert "Hoje você gastou R$ 10,00. Sem gastos ontem" in message(session, ReportKind.DAILY)


def test_zero_and_extreme_changes(session: Session, add: Add) -> None:
    assert "Hoje você não teve gastos, assim como ontem." in message(session, ReportKind.DAILY)
    add(date(2026, 12, 21), -1000)
    assert "Hoje você não teve gastos (ontem: R$ 10,00)." in message(session, ReportKind.DAILY)
    add(TODAY, -5200)
    assert "*5,2 vezes* o que gastou ontem (R$ 10,00)" in message(session, ReportKind.DAILY)


def test_weekly(session: Session, add: Add) -> None:
    add(date(2026, 12, 18), -30000)
    add(date(2026, 12, 18), -9000, "Delivery")
    add(date(2026, 12, 11), -30000)
    text = message(session, ReportKind.WEEKLY)
    assert "Nesta semana você gastou R$ 390,00, *30% a mais* que na semana passada" in text
    assert "R$ 390,00" in text and "O que mais subiu: Alimentação (+R$ " in text


def test_weekly_leaves_the_uncovered_day_out_of_both_weeks(session: Session, add: Add) -> None:
    synced(session, datetime(2026, 12, 22, 23, tzinfo=UTC))
    add(date(2026, 12, 21), -5000)
    add(date(2026, 12, 14), -10000)
    add(date(2026, 12, 15), -99900)  # same weekday as today: not compared
    text = message(session, ReportKind.WEEKLY)
    assert "Nesta semana, até 21/12, você gastou R$ 50,00, *50% a menos* que nos mesmos" in text


def test_monthly_closed_and_in_progress(session: Session, add: Add) -> None:
    add(date(2026, 10, 31), -10000)
    add(date(2026, 11, 30), -12000)
    add(date(2026, 11, 5), 50000, "Rendimentos")
    closed = message(session, ReportKind.MONTHLY, date(2026, 12, 1))
    assert "Em novembro você gastou R$ 120,00, *20% a mais* que em outubro" in closed
    assert "Entrou R$ 500,00 e sobrou R$ 380,00" in closed
    add(date(2026, 12, 3), -3000)
    add(date(2026, 11, 3), -6000)
    so_far = message(session, ReportKind.MONTHLY)
    assert "Em dezembro, até o dia 22, você gastou R$ 30,00, *50% a menos*" in so_far
    assert "no mesmo período de novembro (R$ 60,00)" in so_far


def test_outdated_connection_is_flagged(session: Session, add: Add) -> None:
    synced(session, datetime(2026, 12, 11, 10, tzinfo=UTC))
    text = message(session, ReportKind.DAILY)
    assert "⚠️ Banco X sem dados novos desde 10/12" in text


def test_text_goes_with_the_pdf(
    session: Session, add: Add, monkeypatch: pytest.MonkeyPatch, tmp_path: object
) -> None:
    settings = Settings(
        _env_file=None,
        modules="finance",
        reports_dir=str(tmp_path),
        uazapi_base_url="https://exemplo.uazapi.test",
        uazapi_token=SecretStr("tok"),
        whatsapp_report_number="85999990000",
    )
    sent: list[str] = []
    monkeypatch.setattr(service, "send_document", lambda _s, _pdf, _name, text: sent.append(text))
    add(TODAY, -1000)
    run = service.generate(session, settings, ReportKind.DAILY, ref=TODAY)
    assert run.status == "sent" and "Hoje você gastou R$ 10,00" in sent[0]

    from app.modules.finance import summary

    def broken(*_: object) -> None:
        raise RuntimeError

    monkeypatch.setattr(summary, "data_coverage", broken)
    run = service.generate(session, settings, ReportKind.DAILY, ref=TODAY)
    assert run.status == "sent" and sent[1] == "*Relatório do dia* · Terça, 22/12/2026"


def test_scheduled_report_refreshes_data_first(monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    calls: list[str] = []
    module = SimpleNamespace(refresh=lambda: calls.append("refresh"))
    monkeypatch.setattr(jobs, "enabled_modules", lambda _s: [module, SimpleNamespace(refresh=None)])

    def fake_generate(*_: object, **__: object) -> SimpleNamespace:
        calls.append("generate")
        return SimpleNamespace(status="saved")

    monkeypatch.setattr(jobs, "generate", fake_generate)
    jobs.report_job("daily")
    assert calls == ["refresh", "generate"]
