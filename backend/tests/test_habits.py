from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import clock
from app.modules import SeedOptions
from app.modules.habits import stats
from app.modules.habits.models import Habit
from app.modules.habits.report import report_sections
from app.modules.habits.seed import seed
from app.reports.blocks import ReportContext, ReportKind

TODAY = date(2026, 12, 7)  # a Monday


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clock, "today", lambda: TODAY)


def _habit(mask: int = 0b1111111, target: int = 1) -> Habit:
    return Habit(name="x", target=target, days_mask=mask, created_on=TODAY - timedelta(days=30))


def test_streak_skips_unscheduled_days_and_unfinished_today() -> None:
    weekdays = _habit(mask=0b0011111)
    # done Wed, Thu, Fri last week; the weekend is not scheduled; today (Mon) not done yet
    counts = {TODAY - timedelta(days=d): 1 for d in (3, 4, 5)}
    s = stats.habit_stats(weekdays, counts, TODAY)
    assert s.streak == 3
    assert not s.done_today
    counts[TODAY] = 1
    assert stats.habit_stats(weekdays, counts, TODAY).streak == 4


def test_streak_breaks_on_a_missed_day_and_best_is_kept() -> None:
    h = _habit(target=2)
    counts = {TODAY - timedelta(days=d): 2 for d in range(1, 6)}  # 5 days in a row
    counts[TODAY - timedelta(days=6)] = 1  # below target: breaks
    counts.update({TODAY - timedelta(days=d): 2 for d in range(7, 15)})  # 8 days
    s = stats.habit_stats(h, counts, TODAY)
    assert s.streak == 5
    assert s.best_streak == 8
    assert s.rate_30d == round(100 * 13 / 29)  # today is not over yet


def test_habit_api_checkins_and_demo_cleanup(client: TestClient, session: Session) -> None:
    seed(session, SeedOptions())
    session.commit()
    assert all(h["demo"] for h in client.get("/api/habits/habits").json())

    created = client.post(
        "/api/habits/habits", json={"name": "Beber água", "target": 8, "unit": "copos"}
    ).json()
    habits = client.get("/api/habits/habits").json()
    assert [h["name"] for h in habits] == ["Beber água"]  # demo gone

    r = client.put(f"/api/habits/habits/{created['id']}/checkin", json={"count": 8})
    assert r.json()["done_today"] and r.json()["streak"] == 1
    yesterday = (TODAY - timedelta(days=1)).isoformat()
    r = client.put(
        f"/api/habits/habits/{created['id']}/checkin", json={"day": yesterday, "count": 8}
    )
    assert r.json()["streak"] == 2
    assert r.json()["created_on"] == yesterday  # backfill extends history
    tomorrow = (TODAY + timedelta(days=1)).isoformat()
    r = client.put(
        f"/api/habits/habits/{created['id']}/checkin", json={"day": tomorrow, "count": 1}
    )
    assert r.status_code == 422
    r = client.put(f"/api/habits/habits/{created['id']}/checkin", json={"count": 0})
    assert r.json()["count_today"] == 0 and r.json()["streak"] == 1

    hist = client.get(f"/api/habits/habits/{created['id']}/history", params={"days": 7}).json()
    assert len(hist["days"]) == 7
    assert hist["days"][-2][1] == 8


def test_tasks_order_overdue_and_done(client: TestClient) -> None:
    late = client.post(
        "/api/habits/tasks",
        json={"title": "Renovar CNH", "due_date": (TODAY - timedelta(days=2)).isoformat()},
    ).json()
    assert late["overdue"]
    client.post("/api/habits/tasks", json={"title": "Sem prazo"})
    client.post(
        "/api/habits/tasks",
        json={"title": "Amanhã", "due_date": (TODAY + timedelta(days=1)).isoformat()},
    )
    titles = [t["title"] for t in client.get("/api/habits/tasks").json()]
    assert titles == ["Renovar CNH", "Amanhã", "Sem prazo"]

    done = client.post(f"/api/habits/tasks/{late['id']}/done", json={"done": True}).json()
    assert done["done"] and not done["overdue"]
    assert len(client.get("/api/habits/tasks").json()) == 2
    assert [t["title"] for t in client.get("/api/habits/tasks?status=done").json()] == [
        "Renovar CNH"
    ]


def test_reports_skip_demo_and_show_real_habits(client: TestClient, session: Session) -> None:
    seed(session, SeedOptions())
    session.commit()
    ctx = ReportContext(ReportKind.WEEKLY, TODAY - timedelta(days=7), TODAY, TODAY)
    assert report_sections(session, ctx) == []

    h = client.post("/api/habits/habits", json={"name": "Ler"}).json()
    for d in range(1, 8):
        day = (TODAY - timedelta(days=d)).isoformat()
        client.put(f"/api/habits/habits/{h['id']}/checkin", json={"day": day, "count": 1})
    session.expire_all()
    sections = report_sections(session, ctx)
    assert sections and sections[0].title == "Hábitos e tarefas"

    daily = ReportContext(ReportKind.DAILY, TODAY - timedelta(days=1), TODAY, TODAY)
    assert report_sections(session, daily)
