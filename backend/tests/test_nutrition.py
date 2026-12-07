from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import clock
from app.config import Settings
from app.modules.nutrition import api as nutrition_api
from app.modules.nutrition import interpret as interpret_mod
from app.modules.nutrition import taco, transcribe

TODAY = date(2026, 12, 7)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clock, "today", lambda: TODAY)


def test_taco_table_and_search() -> None:
    assert len(taco.foods()) == 597
    rice = taco.search("arroz branco")[0]
    assert rice.name == "Arroz, tipo 1, cozido" and rice.kcal == 128
    assert taco.search("pão francês")[0].name == "Pão, trigo, francês"
    assert taco.search("ovo cozido")[0].name.startswith("Ovo, de galinha, inteiro, cozido")
    assert taco.grams_for(rice, 2, "colheres de sopa") == 50
    assert taco.grams_for(rice, 150, "g") == 150
    bread = taco.search("pão francês")[0]
    assert taco.grams_for(bread, 2, "unidades") == 100


def test_interpret_matches_and_portions() -> None:
    def fake_ai(settings: Settings, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        assert "arroz" in prompt
        return {
            "items": [
                {"description": "arroz branco cozido", "quantity": 3, "unit": "colheres de sopa",
                 "grams": 90, "meal": "lunch"},
                {"description": "bife grelhado", "quantity": 1, "unit": "unidade",
                 "grams": 120, "meal": "lunch"},
                {"description": "coisa estranha xyz", "quantity": 1, "unit": "unidade",
                 "grams": 0, "meal": "jantarzinho"},
            ]
        }  # fmt: skip

    items = interpret_mod.interpret(Settings(_env_file=None), "almocei arroz e bife", ai=fake_ai)
    rice, steak, odd = items
    assert rice.food is not None and rice.grams == 75 and rice.grams_source == "measure"
    assert steak.grams == 120 and steak.grams_source == "estimate"
    assert odd.food is None and odd.grams == 100 and odd.meal == "other"


def test_diary_summary_and_goals(client: TestClient, session: Session) -> None:
    rice = taco.search("arroz branco")[0]
    body = [
        {"date": TODAY.isoformat(), "meal": "lunch", "taco_id": rice.id, "grams": 200},
        {"date": TODAY.isoformat(), "meal": "dinner", "taco_id": rice.id, "grams": 100},
    ]
    created = client.post("/api/nutrition/entries", json=body).json()
    assert created[0]["kcal"] == 256 and created[0]["protein_dg"] == round(rice.protein_g * 20)
    assert (
        client.put("/api/nutrition/goals", json={"kcal": 2000, "protein_g": 150}).status_code == 200
    )
    summary = client.get("/api/nutrition/summary").json()
    assert summary["today"]["kcal"] == 384 and summary["goals"]["kcal"] == 2000
    assert summary["streak_days"] == 1
    entry_id = created[1]["id"]
    assert client.delete(f"/api/nutrition/entries/{entry_id}").status_code == 204
    assert len(client.get("/api/nutrition/entries").json()) == 1


def test_custom_food(client: TestClient) -> None:
    food = client.post(
        "/api/nutrition/custom-foods",
        json={"name": "Whey protein baunilha", "kcal": 400, "protein_g": 80, "portion_grams": 30},
    ).json()
    assert food["custom"] is True
    found = client.get("/api/nutrition/foods", params={"q": "whey"}).json()
    assert found[0]["name"] == "Whey protein baunilha"
    entry = client.post(
        "/api/nutrition/entries",
        json=[{"date": TODAY.isoformat(), "custom_food_id": food["id"], "grams": 30}],
    ).json()[0]
    assert entry["kcal"] == 120 and entry["protein_dg"] == 240


def test_transcribe_without_engine_explains(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(transcribe, "local_available", lambda: False)
    monkeypatch.setattr(
        nutrition_api, "get_settings", lambda: Settings(_env_file=None, openai_api_key="")
    )
    response = client.post("/api/nutrition/transcribe", json={"content_base64": "AAAA"})
    assert response.status_code == 503 and "[audio]" in response.json()["detail"]


def test_transcribe_deletes_audio(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> None:
    seen: list[str] = []

    def fake_local(model: str, path: str) -> str:
        seen.append(path)
        return "comi pão"

    monkeypatch.setattr(transcribe, "local_available", lambda: True)
    monkeypatch.setattr(transcribe, "_local", fake_local)
    text = transcribe.transcribe(Settings(_env_file=None), b"audio-bytes")
    import os

    assert text == "comi pão" and not os.path.exists(seen[0])


def test_report_sections(client: TestClient, session: Session) -> None:
    from datetime import timedelta

    from app.modules.nutrition.report import report_sections
    from app.reports.blocks import ReportContext, ReportKind

    rice = taco.search("arroz branco")[0]
    client.post(
        "/api/nutrition/entries",
        json=[{"date": TODAY.isoformat(), "meal": "lunch", "taco_id": rice.id, "grams": 200}],
    )
    client.put("/api/nutrition/goals", json={"kcal": 2000})
    ctx = ReportContext(ReportKind.DAILY, TODAY, TODAY + timedelta(1), TODAY)
    assert report_sections(session, ctx)[0].title == "Alimentação"
    week = ReportContext(ReportKind.WEEKLY, TODAY - timedelta(6), TODAY + timedelta(1), TODAY)
    assert report_sections(session, week)
