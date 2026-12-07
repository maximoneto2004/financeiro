import base64
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import clock
from app.config import get_settings
from app.modules import SeedOptions
from app.modules.documents.models import Document
from app.modules.documents.report import report_sections
from app.modules.documents.seed import seed
from app.modules.documents.status import nudge_today, status
from app.reports.blocks import ReportContext, ReportKind, Table

TODAY = date(2026, 12, 7)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(clock, "today", lambda: TODAY)
    monkeypatch.setattr(get_settings(), "documents_dir", str(tmp_path / "docs"))


def _doc(days: int, remind: int = 30) -> Document:
    return Document(
        name="x", expires_on=TODAY + timedelta(days=days), remind_days=remind, archived=False
    )


def test_status_and_nudges() -> None:
    assert status(_doc(-1), TODAY) == "expired"
    assert status(_doc(10), TODAY) == "expiring"
    assert status(_doc(31), TODAY) == "ok"
    assert status(Document(name="x", remind_days=30), TODAY) == "none"
    assert nudge_today(_doc(60, remind=60), TODAY)  # first reminder
    assert not nudge_today(_doc(59, remind=60), TODAY)
    assert nudge_today(_doc(7), TODAY)
    assert not nudge_today(_doc(60), TODAY)  # 60 is a nudge day, but outside the window
    assert nudge_today(_doc(-7), TODAY) and not nudge_today(_doc(-3), TODAY)


def test_api_orders_by_urgency_and_clears_demo(client: TestClient, session: Session) -> None:
    seed(session, SeedOptions())
    session.commit()
    assert all(d["demo"] for d in client.get("/api/documents").json())
    for name, days in (("Passaporte", 900), ("CNH", 20), ("RG", None), ("Seguro", -2)):
        expires = (TODAY + timedelta(days=days)).isoformat() if days is not None else None
        r = client.post("/api/documents", json={"name": name, "expires_on": expires})
        assert r.status_code == 201
    docs = client.get("/api/documents").json()
    assert [d["name"] for d in docs] == ["Seguro", "CNH", "Passaporte", "RG"]
    assert [d["status"] for d in docs] == ["expired", "expiring", "ok", "none"]


def test_attachment_roundtrip(client: TestClient) -> None:
    doc = client.post("/api/documents", json={"name": "Garantia TV"}).json()
    content = b"%PDF-1.4 fake"
    r = client.put(
        f"/api/documents/{doc['id']}/file",
        json={
            "file_name": "../nota fiscal.pdf",
            "content_base64": base64.b64encode(content).decode(),
        },
    )
    assert r.json()["file_name"] == "nota fiscal.pdf"
    got = client.get(f"/api/documents/{doc['id']}/file")
    assert got.content == content
    stored = list(Path(get_settings().documents_dir).iterdir())
    assert [p.name for p in stored] == [f"{doc['id']}-nota fiscal.pdf"]
    client.delete(f"/api/documents/{doc['id']}")
    assert not list(Path(get_settings().documents_dir).iterdir())


def test_reports(client: TestClient, session: Session) -> None:
    client.post(
        "/api/documents",
        json={"name": "CNH", "expires_on": (TODAY + timedelta(days=7)).isoformat()},
    )
    client.post(
        "/api/documents",
        json={"name": "Passaporte", "expires_on": (TODAY + timedelta(days=80)).isoformat()},
    )
    daily = ReportContext(ReportKind.DAILY, TODAY, TODAY + timedelta(days=1), TODAY)
    table = report_sections(session, daily)[0].blocks[0]
    assert isinstance(table, Table) and [r[0] for r in table.rows] == ["CNH"]
    monthly = ReportContext(ReportKind.MONTHLY, date(2026, 11, 1), date(2026, 12, 1), TODAY)
    # monthly looks 90 days ahead from the last day covered (30/11)
    table = report_sections(session, monthly)[0].blocks[0]
    assert isinstance(table, Table) and [r[0] for r in table.rows] == ["CNH", "Passaporte"]


def test_attachment_only_pdf_or_images(client: TestClient) -> None:
    doc = client.post("/api/documents", json={"name": "Contrato"}).json()
    body = {"file_name": "virus.exe", "content_base64": base64.b64encode(b"MZ").decode()}
    assert client.put(f"/api/documents/{doc['id']}/file", json=body).status_code == 415
    body["file_name"] = "foto.JPG"
    assert client.put(f"/api/documents/{doc['id']}/file", json=body).status_code == 200
    got = client.get(f"/api/documents/{doc['id']}/file")
    assert got.headers["content-type"] == "image/jpeg"
    assert got.headers["x-content-type-options"] == "nosniff"
