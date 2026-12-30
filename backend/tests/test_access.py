"""Verify visitor/admin boundaries using real cookies and isolated SQLite storage."""
import asyncio

import pytest
from fastapi.testclient import TestClient

from conftest import PASSWORD
from app.core.errors import LLMProviderDiagnosticError, ProviderFailure
from app.interfaces.http import dependencies
from app.infrastructure.llm.providers.ollama_provider import OllamaProvider
from app.main import create_app


def browser(app):
    return TestClient(app, base_url="https://testserver", headers={"X-Orion-Request": "1"})


def test_authentication_rotation_and_isolation():
    app = create_app()
    a, b = browser(app), browser(app)
    session = a.get("/auth/session")
    assert session.json() == {"role": "visitor"}
    assert all(flag in session.headers["set-cookie"].lower() for flag in ("httponly", "secure", "samesite=strict"))
    for path in ("/provider/status", "/provider/config", "/provider/ollama/models", "/router/status", "/cache/entries", "/docs"):
        assert a.get(path).status_code == 403
    assert a.post("/provider/switch", json={}).status_code == 403
    assert a.delete("/cache").status_code == 403
    assert a.post("/auth/login", json={"password": "wrong"}).status_code == 401
    assert a.post("/auth/login", json={"password": PASSWORD}, headers={"X-Orion-Request": ""}).status_code == 403
    assert a.post("/chat", json={"message": "2+2"}).json()["response"] == "4"
    assert len(a.get("/history").json()) == 1
    assert b.get("/history").json() == []
    old = a.cookies.get("orion_session")
    assert a.post("/auth/login", json={"password": PASSWORD}).json()["role"] == "admin"
    assert a.cookies.get("orion_session") != old
    assert a.get("/provider/config").status_code == 200
    stolen = a.cookies.get("orion_session")
    assert a.post("/auth/logout", json={}).json()["role"] == "visitor"
    assert a.get("/history").json() == []
    assert b.get("/provider/config", headers={"Cookie": "orion_session=" + stolen}).status_code == 403


def test_server_policy(monkeypatch):
    monkeypatch.setenv("VISITOR_MODEL", "approved:local")
    calls = []

    async def generate(self, prompt):
        calls.append(self._model)
        if len(calls) > 1:
            raise LLMProviderDiagnosticError(ProviderFailure.OLLAMA_UNAVAILABLE)
        return "local answer"

    async def inventory(self):
        return {"approved:local": {}}

    monkeypatch.setattr(OllamaProvider, "inventory", inventory)
    monkeypatch.setattr(OllamaProvider, "generate_response", generate)
    monkeypatch.setattr(dependencies, "get_chat_service", lambda *_: pytest.fail("cloud factory called"))
    client = browser(create_app())
    for field in ("provider", "model", "execution_mode", "owner"):
        assert client.post("/chat", json={"message": "Hi", field: "override"}).status_code == 422
    assert client.post("/chat?provider=groq", json={"message": "Hi"}).status_code == 422
    body = client.post("/chat", json={"message": "Explain recursion"}).json()
    assert "local answer" in body["response"]
    assert body["orion_insight"]["execution_mode"] == "AUTOMATIC"
    assert body["orion_insight"].get("execution_trace") is None
    assert client.post("/chat", json={"message": "Explain memoization"}).status_code == 200
    assert calls == ["approved:local", "approved:local"]


def test_resource_bounds(monkeypatch):
    monkeypatch.setenv("CHAT_REQUESTS_PER_MINUTE", "2")
    monkeypatch.setenv("CHAT_INPUT_CHARS", "12")
    monkeypatch.setenv("CHAT_OUTPUT_CHARS", "5")
    monkeypatch.setenv("CHAT_QUEUE_SIZE", "0")
    app = create_app()
    client = browser(app)
    assert client.post("/chat", json={"message": "x"*13}).status_code == 422
    assert len(client.post("/chat", json={"message": "Hello"}).json()["response"]) == 5
    assert browser(app).post("/chat", json={"message": "Hi"}).status_code == 429

    async def busy():
        async with app.state.limits.admit():
            with pytest.raises(Exception) as exc:
                async with app.state.limits.admit():
                    pytest.fail("Queue overflow")
            assert exc.value.status_code == 429
    asyncio.run(busy())
