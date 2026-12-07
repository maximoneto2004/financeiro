from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import clock
from app.modules import SeedOptions
from app.modules.goals.models import Goal, GoalKind
from app.modules.goals.progress import progress
from app.modules.goals.report import report_sections
from app.modules.goals.seed import seed
from app.reports.blocks import Metrics, Progress, ReportContext, ReportKind

TODAY = date(2026, 12, 7)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clock, "today", lambda: TODAY)


def test_number_progress_works_downwards_and_pace() -> None:
    goal = Goal(
        title="Peso",
        kind=GoalKind.NUMBER,
        start_value=90,
        target_value=80,
        current_value=88,
        status="active",
        created_on=TODAY - timedelta(days=50),
        target_date=TODAY + timedelta(days=50),
    )
    goal.milestones = []
    p = progress(goal, TODAY)
    assert p.share == pytest.approx(0.2)
    assert p.expected == pytest.approx(0.5)
    assert p.pace == "behind"
    goal.current_value = 84
    assert progress(goal, TODAY).pace == "ahead"
    goal.target_date = TODAY - timedelta(days=1)
    assert progress(goal, TODAY).pace == "late"


def test_goal_api_milestones_complete_the_goal(client: TestClient, session: Session) -> None:
    seed(session, SeedOptions())
    session.commit()
    assert all(g["demo"] for g in client.get("/api/goals").json())

    goal = client.post(
        "/api/goals",
        json={"title": "Tirar o passaporte", "area": "Viagem", "milestones": ["Agendar", "Ir"]},
    ).json()
    assert [g["title"] for g in client.get("/api/goals").json()] == ["Tirar o passaporte"]
    first, second = goal["milestones"]
    r = client.post(f"/api/goals/{goal['id']}/milestones/{first['id']}/done", json={"done": True})
    assert r.json()["share"] == 0.5 and r.json()["status"] == "active"
    r = client.post(f"/api/goals/{goal['id']}/milestones/{second['id']}/done", json={"done": True})
    assert r.json()["status"] == "done" and r.json()["done_on"] == TODAY.isoformat()
    r = client.post(f"/api/goals/{goal['id']}/milestones/{second['id']}/done", json={"done": False})
    assert r.json()["status"] == "active" and r.json()["done_on"] is None


def test_number_goal_values(client: TestClient) -> None:
    bad = client.post("/api/goals", json={"title": "x", "kind": "number", "start_value": 1})
    assert bad.status_code == 422
    goal = client.post(
        "/api/goals",
        json={"title": "Correr", "kind": "number", "start_value": 3, "target_value": 10},
    ).json()
    assert goal["current_value"] == 3
    gid = goal["id"]
    client.post(f"/api/goals/{gid}/value", json={"value": 5})
    # an older value does not replace the latest one
    old = client.post(
        f"/api/goals/{gid}/value",
        json={"value": 4, "day": (TODAY - timedelta(days=10)).isoformat()},
    ).json()
    assert old["current_value"] == 5
    done = client.post(f"/api/goals/{gid}/value", json={"value": 10}).json()
    assert done["status"] == "done"
    last = done["checkpoints"][-1]["id"]
    undone = client.delete(f"/api/goals/{gid}/checkpoints/{last}").json()
    assert undone["status"] == "active" and undone["current_value"] == 5


def test_report_lists_active_goals(client: TestClient, session: Session) -> None:
    client.post("/api/goals", json={"title": "Aprender inglês", "milestones": ["A", "B"]})
    ctx = ReportContext(ReportKind.MONTHLY, date(2026, 11, 1), date(2026, 12, 1), TODAY)
    sections = report_sections(session, ctx)
    assert sections[0].title == "Metas de vida"
    assert isinstance(sections[0].blocks[0], Metrics)
    assert any(isinstance(b, Progress) for b in sections[0].blocks)
    daily = ReportContext(ReportKind.DAILY, TODAY, TODAY + timedelta(days=1), TODAY)
    assert report_sections(session, daily) == []


def test_area_reuses_existing_spelling(client: TestClient) -> None:
    a = client.post("/api/goals", json={"title": "Correr", "area": "saude"}).json()
    b = client.post("/api/goals", json={"title": "Ler", "area": "  estudos "}).json()
    c = client.post("/api/goals", json={"title": "Livro 2", "area": "ESTUDOS"}).json()
    assert a["area"] == "Saúde"
    assert b["area"] == "Estudos" and c["area"] == "Estudos"
