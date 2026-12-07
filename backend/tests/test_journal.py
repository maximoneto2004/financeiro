from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import clock
from app.modules.journal.report import report_sections
from app.reports.blocks import Metrics, ReportContext, ReportKind

TODAY = date(2026, 12, 7)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clock, "today", lambda: TODAY)


def _save(client: TestClient, day: date, **body: object) -> dict[str, object]:
    r = client.put(f"/api/journal/day/{day.isoformat()}", json=body)
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


def test_save_and_read_a_day(client: TestClient) -> None:
    saved = _save(
        client, TODAY, mood=4, text="  Dia bom de trabalho  ", tags=["#Trabalho", "foco", "foco"]
    )
    assert saved["text"] == "Dia bom de trabalho"
    assert saved["tags"] == ["trabalho", "foco"]
    assert saved["words"] == 4
    _save(client, TODAY, mood=5, text="Mudei de ideia", tags=[])  # one entry per day
    day = client.get(f"/api/journal/day/{TODAY.isoformat()}").json()
    assert day["entry"]["mood"] == 5 and day["prompt"]
    future = client.put(f"/api/journal/day/{(TODAY + timedelta(days=1)).isoformat()}", json={})
    assert future.status_code == 422


def test_on_this_day_search_and_stats(client: TestClient) -> None:
    _save(client, date(2025, 12, 7), mood=2, text="Um ano atrás", tags=["viagem"])
    _save(client, date(2026, 11, 7), mood=3, text="Um mês atrás")
    for d in range(0, 3):
        _save(
            client, TODAY - timedelta(days=d + 1), mood=4, energy=3, text="seguido", tags=["treino"]
        )
    day = client.get(f"/api/journal/day/{TODAY.isoformat()}").json()
    assert [label for label, _ in day["on_this_day"]] == ["Há 1 mês", "Há 1 ano"]
    assert [e["text"] for e in client.get("/api/journal/entries", params={"q": "ano"}).json()] == [
        "Um ano atrás"
    ]
    assert len(client.get("/api/journal/entries", params={"tag": "treino"}).json()) == 3
    stats = client.get("/api/journal/stats", params={"days": 30}).json()
    assert stats["streak"] == 3  # today not written yet does not break it
    assert stats["entries"] == 3 and stats["total_entries"] == 5  # 07/11 is 31 days ago
    assert stats["average_mood"] == 4
    assert stats["top_tags"][0] == ["treino", 3]
    assert len(stats["days"]) == 30


def test_report_never_includes_text(client: TestClient, session: Session) -> None:
    _save(client, TODAY - timedelta(days=1), mood=5, energy=4, text="segredo")
    ctx = ReportContext(ReportKind.WEEKLY, TODAY - timedelta(days=7), TODAY, TODAY)
    section = report_sections(session, ctx)[0]
    assert section.title == "Diário"
    assert isinstance(section.blocks[0], Metrics)
    assert "segredo" not in repr(section)
