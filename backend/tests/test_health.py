
from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health_check():
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "service": "claimflow-api",
    }


def test_root_endpoint():
    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {
        "application": "ClaimFlow",
        "message": "Welcome to ClaimFlow API",
        "version": "0.1.0",
    }


def test_unknown_endpoint():
    response = client.get("/api/nonexistent")

    assert response.status_code == 404
