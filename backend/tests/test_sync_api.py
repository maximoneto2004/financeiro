from fastapi.testclient import TestClient


def test_status_without_configuration(client: TestClient) -> None:
    body = client.get("/api/finance/sync/status").json()
    assert body["runs"] == []
    assert "configured" in body


def test_sync_requires_configuration(client: TestClient, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from app import config

    monkeypatch.setattr(
        "app.modules.finance.sync_api.get_settings",
        lambda: config.Settings(_env_file=None),
    )
    response = client.post("/api/finance/sync")
    assert response.status_code == 400
    assert "PLUGGY" in response.json()["detail"]
