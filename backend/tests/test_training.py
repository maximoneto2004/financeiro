from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.modules import SeedOptions
from app.modules.training import stats
from app.modules.training.models import Exercise, Workout
from app.modules.training.seed import ensure_catalog, seed

TODAY = date(2026, 12, 7)  # a Monday


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clock, "today", lambda: TODAY)


@pytest.fixture
def ids(session: Session) -> dict[str, int]:
    ensure_catalog(session)
    session.commit()
    return {e.name: e.id for e in session.scalars(select(Exercise))}


def _workout(client: TestClient, day: date, sets: list[tuple[int, float, int]]) -> dict[str, Any]:
    body = {
        "date": day.isoformat(),
        "title": "Empurrar",
        "sets": [
            {"exercise_id": ex, "weight_g": int(kg * 1000), "reps": reps} for ex, kg, reps in sets
        ],
    }
    response = client.post("/api/training/workouts", json=body)
    assert response.status_code == 201, response.text
    data: dict[str, Any] = response.json()
    return data


def test_e1rm_and_kg() -> None:
    assert stats.e1rm(100_000, 1) == 100_000
    assert stats.e1rm(100_000, 10) == 133_333
    assert stats.e1rm(0, 5) == 0
    assert stats.kg(62_500) == "62,5 kg" and stats.kg(60_000) == "60 kg"
    assert stats.kg(1_317_500) == "1.317,5 kg"


def test_records_and_goal(client: TestClient, ids: dict[str, int]) -> None:
    bench = ids["Supino reto com barra"]
    first = _workout(client, TODAY - timedelta(days=14), [(bench, 60, 8), (bench, 60, 8)])
    assert first["new_records"] == []  # the first session is the baseline
    client.post(
        "/api/training/goals",
        json={"exercise_id": bench, "target_weight_g": 65_000, "target_reps": 5},
    )
    second = _workout(client, TODAY - timedelta(days=7), [(bench, 65, 6), (bench, 65, 5)])
    kinds = {r["kind"] for r in second["new_records"]}
    assert kinds == {"weight"}  # less volume than the first session
    progress = client.get(f"/api/training/exercises/{bench}/progress").json()
    assert [p["top_weight_g"] for p in progress["points"]] == [60_000, 65_000]
    assert progress["best_e1rm_g"] == stats.e1rm(65_000, 6)
    overview = client.get("/api/training/overview").json()
    goal = overview["goals"][0]
    assert goal["share"] == 100 and goal["achieved_at"] == (TODAY - timedelta(days=7)).isoformat()
    assert overview["titles"] == ["Empurrar"]
    split = overview["muscle_split"]
    assert len(split) == 1 and split[0]["sets"] == 4
    medals = {m["key"]: m["earned"] for m in overview["medals"]}
    assert medals["first"] and medals["pr1"] and not medals["w10"]


def test_bodyweight_tracks_reps(client: TestClient, ids: dict[str, int]) -> None:
    pull = ids["Barra fixa"]
    _workout(client, TODAY - timedelta(days=3), [(pull, 0, 6)])
    second = _workout(client, TODAY - timedelta(days=1), [(pull, 0, 8)])
    assert [r["kind"] for r in second["new_records"]] == ["reps"]


def test_streak_counts_consecutive_target_weeks() -> None:
    workouts = [
        Workout(date=d)
        for d in [
            date(2026, 11, 16), date(2026, 11, 18), date(2026, 11, 20),  # hit
            date(2026, 11, 23), date(2026, 11, 25), date(2026, 11, 27),  # hit
            date(2026, 11, 30), date(2026, 12, 2), date(2026, 12, 4),  # hit
            date(2026, 12, 7),  # running week, not hit yet: does not break the streak
        ]
    ]  # fmt: skip
    s = stats.streak(workouts, 3, TODAY)
    assert (s.current_weeks, s.best_weeks, s.this_week) == (3, 3, 1)
    gap = [*workouts[:3], *workouts[6:]]
    assert stats.streak(gap, 3, TODAY).current_weeks == 1


def test_demo_is_replaced_by_first_real_workout(
    client: TestClient, session: Session, ids: dict[str, int]
) -> None:
    from app.modules.training.seed import seed_demo

    assert seed_demo(session) > 10
    session.commit()
    assert client.get("/api/training/overview").json()["demo"] is True
    _workout(client, TODAY, [(ids["Agachamento livre"], 80, 5)])
    data = client.get("/api/training/workouts").json()
    assert len(data) == 1 and not data[0]["demo"]


def test_seed_creates_catalog_once(session: Session) -> None:
    lines = seed(session, SeedOptions(no_demo=True))
    assert lines and "exercícios" in lines[0]
    assert seed(session, SeedOptions(no_demo=True)) == []


def test_edit_and_delete_workout(client: TestClient, ids: dict[str, int]) -> None:
    saved = _workout(client, TODAY, [(ids["Rosca direta"], 20, 10)])
    wid = saved["workout"]["id"]
    body = {
        "date": TODAY.isoformat(),
        "title": "Braços",
        "sets": [{"exercise_id": ids["Rosca direta"], "weight_g": 22_500, "reps": 10}],
    }
    updated = client.put(f"/api/training/workouts/{wid}", json=body).json()["workout"]
    assert updated["title"] == "Braços" and updated["volume_g"] == 225_000
    assert client.get("/api/training/workouts/last/braços").json()["id"] == wid
    assert client.delete(f"/api/training/workouts/{wid}").status_code == 204
    assert client.get("/api/training/workouts").json() == []


def test_report_sections(session: Session, client: TestClient, ids: dict[str, int]) -> None:
    from app.modules.training.report import report_sections
    from app.reports.blocks import ReportContext, ReportKind

    _workout(client, TODAY, [(ids["Supino reto com barra"], 60, 8)])
    daily = report_sections(
        session, ReportContext(ReportKind.DAILY, TODAY, TODAY + timedelta(1), TODAY)
    )
    assert daily and daily[0].title == "Treino de hoje"
    week = ReportContext(ReportKind.WEEKLY, TODAY - timedelta(6), TODAY + timedelta(1), TODAY)
    assert report_sections(session, week)[0].title == "Treino"


def test_empty_workout_is_rejected(client: TestClient, ids: dict[str, int]) -> None:
    body = {"date": TODAY.isoformat(), "title": "Nada", "sets": []}
    assert client.post("/api/training/workouts", json=body).status_code == 422


def test_reports_skip_demo_and_group_records(session: Session, ids: dict[str, int]) -> None:
    from app.modules.training.report import grouped_records, report_sections
    from app.modules.training.seed import seed_demo
    from app.reports.blocks import ReportContext, ReportKind

    seed_demo(session)
    session.commit()
    week = ReportContext(ReportKind.WEEKLY, TODAY - timedelta(27), TODAY + timedelta(1), TODAY)
    assert report_sections(session, week) == []
    recs = stats.records(session)
    grouped = grouped_records(recs)
    assert len(grouped) < len(recs)
    assert any(" e " in label for _, label in grouped)
