"""Operational health and readiness regression tests."""

from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.main import app


def test_database_readiness():
    with TestClient(app) as client:
        response = client.get("/api/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "database": "available",
    }


def test_database_unavailable():
    with patch(
        "app.main.SessionLocal",
        side_effect=OperationalError(
            "SELECT 1",
            {},
            Exception("Synthetic private database error"),
        ),
    ):
        with TestClient(app) as client:
            response = client.get("/api/ready")

    assert response.status_code == 503
    assert "Synthetic private" not in response.text


def test_liveness_independent_of_database():
    with patch(
        "app.main.SessionLocal",
        side_effect=OperationalError(
            "SELECT 1",
            {},
            Exception("Synthetic database failure"),
        ),
    ):
        with TestClient(app) as client:
            response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
