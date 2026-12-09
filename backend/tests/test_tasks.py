from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import clock
from app.modules.tasks.report import report_sections
from app.reports.blocks import ReportContext, ReportKind

TODAY = clock.today()


def test_tasks_order_overdue_and_done(client: TestClient) -> None:
    late = client.post(
        "/api/tasks",
        json={"title": "Renovar CNH", "due_date": (TODAY - timedelta(days=2)).isoformat()},
    ).json()
    assert late["overdue"]
    client.post("/api/tasks", json={"title": "Sem prazo"})
    client.post(
        "/api/tasks",
        json={"title": "Amanhã", "due_date": (TODAY + timedelta(days=1)).isoformat()},
    )
    titles = [t["title"] for t in client.get("/api/tasks").json()]
    assert titles == ["Renovar CNH", "Amanhã", "Sem prazo"]

    done = client.post(f"/api/tasks/{late['id']}/done", json={"done": True}).json()
    assert done["done"] and not done["overdue"]
    assert len(client.get("/api/tasks").json()) == 2
    assert [t["title"] for t in client.get("/api/tasks?status=done").json()] == ["Renovar CNH"]

    client.post("/api/tasks/clear-done")
    assert client.get("/api/tasks?status=done").json() == []


def test_report_lists_tasks_due_soon(client: TestClient, session: Session) -> None:
    ctx = ReportContext(ReportKind.WEEKLY, TODAY - timedelta(days=7), TODAY, TODAY)
    assert report_sections(session, ctx) == []
    client.post(
        "/api/tasks",
        json={"title": "Pagar IPVA", "due_date": (TODAY + timedelta(days=2)).isoformat()},
    )
    sections = report_sections(session, ctx)
    assert sections and sections[0].title == "Tarefas"
