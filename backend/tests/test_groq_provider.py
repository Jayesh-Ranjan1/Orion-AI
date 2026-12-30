"""Purpose: verify Groq provider behavior."""

import asyncio

import httpx
import pytest

from app.core.errors import LLMConfigurationError, LLMProviderDiagnosticError, ProviderFailure
from app.infrastructure.llm.providers.grok_provider import GrokProvider
from app.infrastructure.llm.providers.groq_provider import GroqProvider


class FakeAsyncClient:
    """Minimal async client fake for Groq provider tests."""

    def __init__(self, response=None, error: Exception | None = None) -> None:
        self.response = response
        self.error = error
        self.last_url = ""
        self.last_json = {}
        self.last_headers = {}

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback) -> None:
        return None

    async def post(self, url: str, json: dict, headers: dict):
        self.last_url = url
        self.last_json = json
        self.last_headers = headers
        if self.error is not None:
            raise self.error

        return self.response


class FakeResponse:
    """Minimal response fake for successful Groq responses."""

    def __init__(self, data: dict) -> None:
        self._data = data

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return self._data


def test_groq_provider_requires_api_key() -> None:
    """Groq provider should fail fast when GROQ_API_KEY is missing."""
    with pytest.raises(LLMConfigurationError):
        GroqProvider(api_key=None, model="test-model", base_url="https://api.groq.com/openai/v1")


def test_groq_provider_generates_response(monkeypatch) -> None:
    """Groq provider should call the OpenAI-compatible chat completions endpoint."""
    fake_client = FakeAsyncClient(
        response=FakeResponse({"choices": [{"message": {"content": "Hello from Groq"}}]})
    )
    monkeypatch.setattr(
        "app.infrastructure.llm.providers.chat_completions.httpx.AsyncClient",
        lambda timeout: fake_client,
    )
    provider = GroqProvider(api_key="test-key", model="test-model", base_url="https://api.groq.com/openai/v1")

    response = asyncio.run(provider.generate_response("Hello"))

    assert response == "Hello from Groq"
    assert fake_client.last_url == "https://api.groq.com/openai/v1/chat/completions"
    assert fake_client.last_json == {
        "model": "test-model",
        "messages": [{"role": "user", "content": "Hello"}],
    }
    assert fake_client.last_headers["Authorization"] == "Bearer test-key"


@pytest.mark.parametrize("adapter", [GroqProvider, GrokProvider])
@pytest.mark.parametrize(("status_code", "payload", "failure"), [
    (401, {}, ProviderFailure.INVALID_CREDENTIALS),
    (403, {}, ProviderFailure.PERMISSION_DENIED),
    (403, {"error": "No credits: test-secret"}, ProviderFailure.BILLING_RESTRICTED),
    (402, {}, ProviderFailure.BILLING_RESTRICTED),
    (404, {}, ProviderFailure.MODEL_UNAVAILABLE),
    (400, {"error": {"code": "model_decommissioned"}}, ProviderFailure.MODEL_UNAVAILABLE),
    (429, {}, ProviderFailure.RATE_LIMITED),
    (500, {}, ProviderFailure.REQUEST_FAILED),
])
def test_provider_maps_http_status_errors(monkeypatch, caplog, adapter, status_code, payload, failure) -> None:
    """Both adapters return fixed diagnostics without exposing upstream text."""
    request = httpx.Request("POST", "https://example.test/v1/chat/completions")
    response = httpx.Response(status_code=status_code, request=request, json=payload)
    error = httpx.HTTPStatusError("test-secret", request=request, response=response)
    fake_client = FakeAsyncClient(error=error)
    monkeypatch.setattr(
        "app.infrastructure.llm.providers.chat_completions.httpx.AsyncClient",
        lambda timeout: fake_client,
    )
    provider = adapter(api_key="test-secret", model="test-model", base_url="https://example.test/v1")

    with pytest.raises(LLMProviderDiagnosticError) as exc:
        asyncio.run(provider.generate_response("Hello"))
    assert exc.value.failure is failure
    assert "test-secret" not in str(exc.value)
    assert "test-secret" not in caplog.text


def test_groq_provider_maps_timeout(monkeypatch) -> None:
    """Groq timeouts should be wrapped in Orion provider errors."""
    fake_client = FakeAsyncClient(error=httpx.TimeoutException("timeout"))
    monkeypatch.setattr(
        "app.infrastructure.llm.providers.chat_completions.httpx.AsyncClient",
        lambda timeout: fake_client,
    )
    provider = GroqProvider(api_key="test-key", model="test-model", base_url="https://api.groq.com/openai/v1")

    with pytest.raises(LLMProviderDiagnosticError) as exc:
        asyncio.run(provider.generate_response("Hello"))
    assert exc.value.failure is ProviderFailure.TIMEOUT


def test_groq_provider_maps_network_error(monkeypatch) -> None:
    """Groq network errors should be wrapped in Orion provider errors."""
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    fake_client = FakeAsyncClient(error=httpx.ConnectError("network", request=request))
    monkeypatch.setattr(
        "app.infrastructure.llm.providers.chat_completions.httpx.AsyncClient",
        lambda timeout: fake_client,
    )
    provider = GroqProvider(api_key="test-key", model="test-model", base_url="https://api.groq.com/openai/v1")

    with pytest.raises(LLMProviderDiagnosticError) as exc:
        asyncio.run(provider.generate_response("Hello"))
    assert exc.value.failure is ProviderFailure.NETWORK_UNAVAILABLE


def test_groq_provider_rejects_unexpected_response(monkeypatch) -> None:
    """Groq response parsing should reject malformed payloads."""
    provider = GroqProvider(api_key="test-key", model="test-model", base_url="https://api.groq.com/openai/v1")

    monkeypatch.setattr(httpx, "AsyncClient", lambda timeout: FakeAsyncClient(FakeResponse({"choices": []})))
    with pytest.raises(LLMProviderDiagnosticError) as exc:
        asyncio.run(provider.generate_response("Hello"))
    assert exc.value.failure is ProviderFailure.REQUEST_FAILED
