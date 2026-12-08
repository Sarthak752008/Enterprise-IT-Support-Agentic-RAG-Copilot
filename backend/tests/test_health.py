"""Smoke tests for Milestone 1 FastAPI foundation."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_endpoint() -> None:
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "running"
    assert data["health"] == "/api/v1/health"


def test_health_endpoint() -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["milestone"] == "M8"
    assert "timestamp" in data


def test_ready_endpoint(client: object) -> None:
    response = client.get("/api/v1/ready")  # type: ignore[attr-defined]
    assert response.status_code == 200
    assert response.json()["status"] == "ready"
