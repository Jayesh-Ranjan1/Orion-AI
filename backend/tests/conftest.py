"""Isolate session storage and authenticate existing privileged API contract tests."""
import secrets

import pytest
from fastapi.testclient import TestClient

from app.core.access import password_hash

PASSWORD = secrets.token_urlsafe(24)
VERIFIER = password_hash(PASSWORD)


@pytest.fixture(autouse=True)
def isolated_access(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'sessions.sqlite3'}")
    monkeypatch.setenv("ADMIN_PASSWORD_HASH", VERIFIER)


def admin_client(app):
    client = TestClient(app, base_url="https://testserver", headers={"X-Orion-Request": "1"})
    assert client.post("/auth/login", json={"password": PASSWORD}).status_code == 200
    return client
