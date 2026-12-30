"""Purpose: verify that the FastAPI application can be imported."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import create_app


def test_create_app_returns_fastapi_instance() -> None:
    """The app factory should return a FastAPI instance."""
    app = create_app()

    assert isinstance(app, FastAPI)


def test_health_check_returns_ok() -> None:
    """The health endpoint should report a healthy service."""
    client = TestClient(create_app())

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
