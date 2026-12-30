"""Exercise Gemini connectivity through the HTTP API without external requests."""

from pathlib import Path

import httpx
import pytest
from conftest import admin_client

from app.core.config import Settings
from app.core.errors import ProviderFailure
from app.infrastructure.llm.config_manager import ProviderConfigManager
from app.interfaces.http.dependencies import get_provider_config_manager
from app.main import create_app


@pytest.mark.parametrize(
    ("outcome", "failure", "state"),
    [
        (200, None, "ONLINE"),
        (401, ProviderFailure.INVALID_CREDENTIALS, "AUTH_ERROR"),
        ("invalid-key-400", ProviderFailure.INVALID_CREDENTIALS, "AUTH_ERROR"),
        (403, ProviderFailure.PERMISSION_DENIED, "OFFLINE"),
        (404, ProviderFailure.MODEL_UNAVAILABLE, "OFFLINE"),
        (429, ProviderFailure.RATE_LIMITED, "OFFLINE"),
        (400, ProviderFailure.INVALID_REQUEST, "OFFLINE"),
        ("timeout", ProviderFailure.TIMEOUT, "OFFLINE"),
        ("network", ProviderFailure.NETWORK_UNAVAILABLE, "OFFLINE"),
        (503, ProviderFailure.REQUEST_FAILED, "OFFLINE"),
        ("missing", None, "NOT_CONFIGURED"),
    ],
)
def test_gemini_probe(outcome, failure, state, monkeypatch, tmp_path: Path, caplog) -> None:
    """Classify sanitized upstream outcomes without activating or persisting a provider."""
    key = "test-secret-not-for-output"
    config_path = tmp_path / "runtime.json"
    manager = ProviderConfigManager(
        Settings(llm_provider="groq", provider_execution_mode="LOCAL_ONLY"),
        config_path=config_path,
    )
    app = create_app()
    app.dependency_overrides[get_provider_config_manager] = lambda: manager
    requests = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert request.headers["x-goog-api-key"] == key
        assert not request.url.query
        assert request.url.path == "/v1beta/models/test-model:generateContent"
        if outcome == "timeout":
            raise httpx.ReadTimeout(key, request=request)
        if outcome == "network":
            raise httpx.ConnectError(key, request=request)
        if outcome == 200:
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "OK"}]}}]})
        if outcome == "invalid-key-400":
            return httpx.Response(400, json={"error": {"message": key, "details": [{"reason": "API_KEY_INVALID"}]}})
        return httpx.Response(outcome, json={"error": {"message": key}})

    client_type = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient",
        lambda **kwargs: client_type(transport=httpx.MockTransport(respond), **kwargs),
    )
    candidate = {"provider": "gemini", "model": "models/test-model", "api_key": "" if outcome == "missing" else key}
    with admin_client(app) as client:
        response = client.post("/provider/test", json=candidate)
        assert client.get("/provider/config").json()["active_provider"] == "Groq"

    assert response.status_code == 200
    result = response.json()
    assert result["status"] == state
    assert result["success"] is (state == "ONLINE")
    assert result["execution_mode"] == "LOCAL_ONLY"
    assert result["message"] == (
        failure.value if failure else
        "Provider connection test succeeded." if outcome == 200 else
        "Provider API key is not configured."
    )
    assert len(requests) == (0 if outcome == "missing" else 1)
    assert key not in response.text
    assert key not in caplog.text
    assert not config_path.exists()
