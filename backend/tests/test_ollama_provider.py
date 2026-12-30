"""Exercise keyless local discovery, routing, and inference."""

import asyncio
import json

import httpx
import pytest
from conftest import admin_client

from app.core.config import Settings
from app.core.errors import LLMConfigurationError, LLMProviderDiagnosticError, ProviderFailure
from app.infrastructure.llm.config_manager import ProviderConfigManager
from app.infrastructure.llm.factory import create_llm_provider
from app.infrastructure.llm.providers.ollama_provider import OllamaProvider
from app.interfaces.http import dependencies
from app.main import create_app


@pytest.fixture
def ollama_server(monkeypatch):
    """Simulate a local daemon and capture all requests."""
    state = {"models": [{"name": "local:1b"}, {"name": "remote:cloud"}, {"name": "alias", "remote_host": "remote"}]}
    requests = []

    def respond(request):
        requests.append(request)
        assert request.url.host == "127.0.0.1"
        assert "authorization" not in request.headers
        if state.get("error"):
            raise state["error"]
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": state["models"]})
        if request.url.path == "/api/show":
            return httpx.Response(200, json=state.get("info", {}))
        assert request.url.path == "/api/chat"
        payload = json.loads(request.content)
        assert payload["model"] == "local:1b"
        assert payload["options"] == {"num_ctx": 2048, "num_predict": 256}
        if state.get("low_memory"):
            return httpx.Response(500, json={"error": "not enough memory"})
        return httpx.Response(200, json={"message": {"content": "OK"}})

    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: original(transport=httpx.MockTransport(respond), **kwargs))
    return state, requests


def test_factory_and_generation(ollama_server):
    provider = create_llm_provider(Settings(llm_provider="ollama", ollama_model="local:1b"))
    assert isinstance(provider, OllamaProvider)
    assert asyncio.run(provider.discover_models()) == ["local:1b"]
    assert asyncio.run(provider.generate_response("Reply OK")) == "OK"


@pytest.mark.parametrize(("model", "state", "failure"), [
    ("local:1b", {"models": []}, ProviderFailure.NO_LOCAL_MODELS),
    ("missing", {}, ProviderFailure.LOCAL_MODEL_MISSING),
    ("remote:cloud", {}, ProviderFailure.LOCAL_MODEL_MISSING),
    ("local:1b", {"info": {"remote_model": "remote"}}, ProviderFailure.LOCAL_MODEL_MISSING),
    ("local:1b", {"error": httpx.ConnectError("offline")}, ProviderFailure.OLLAMA_UNAVAILABLE),
    ("local:1b", {"error": httpx.ReadTimeout("timed out")}, ProviderFailure.TIMEOUT),
    ("local:1b", {"low_memory": True}, ProviderFailure.INSUFFICIENT_RESOURCES),
])
def test_local_diagnostics(ollama_server, model, state, failure):
    server, requests = ollama_server
    server.update(state)
    with pytest.raises(LLMProviderDiagnosticError) as exc:
        asyncio.run(OllamaProvider(model).generate_response("Keep this local"))
    assert exc.value.failure is failure
    if failure is not ProviderFailure.INSUFFICIENT_RESOURCES:
        assert all(request.url.path != "/api/chat" for request in requests)


@pytest.mark.parametrize("url", ["http://example.com:11434", "https://127.0.0.1", "http://evil@localhost:11434"])
def test_remote_endpoints_rejected(url):
    with pytest.raises(LLMConfigurationError):
        OllamaProvider("local:1b", url)


def test_http_switch_and_manual_routing(ollama_server, monkeypatch, tmp_path):
    settings = Settings(llm_provider="gemini", gemini_api_key="test-gemini-key", provider_execution_mode="MANUAL")
    path = tmp_path / "runtime.json"
    manager = ProviderConfigManager(settings, config_path=path)
    monkeypatch.setattr(dependencies, "get_provider_config_manager", lambda: manager)
    app = create_app()
    from app.interfaces.http.endpoints import get_provider_config_manager
    app.dependency_overrides[get_provider_config_manager] = lambda: manager
    with admin_client(app) as client:
        assert client.get("/provider/ollama/models").json() == {"models": ["local:1b"]}
        body = {"provider": "ollama", "model": "local:1b"}
        assert client.post("/provider/test", json=body).json()["success"]
        assert manager.get_active_provider() == "gemini"
        assert not path.exists()
        result = client.post("/provider/switch", json=body).json()
        assert result["success"] and result["execution_mode"] == "MANUAL"
        restored = ProviderConfigManager(settings, config_path=path)
        assert restored.get_status().connected
        assert restored.get_active_config().api_key is None
        response = client.post("/chat", json={"message": "Write a Python function to reverse a linked list."})
        assert response.status_code == 200
        assert "OK" in response.json()["response"]
        assert manager.get_active_provider() == "ollama"
        server, requests = ollama_server
        server["error"] = httpx.ConnectError("daemon stopped")
        requests.clear()
        response = client.post("/chat", json={"message": "Write a Python function to traverse a binary tree."})
        assert response.status_code == 200
        assert [request.url.path for request in requests] == ["/api/tags"]
        assert manager.get_status().message == ProviderFailure.OLLAMA_UNAVAILABLE.value
