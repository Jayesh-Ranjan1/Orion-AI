"""Exercise the dormant adapter and verify it cannot be selected at runtime."""

import asyncio

import httpx
import pytest

from app.core.errors import LLMProviderDiagnosticError, ProviderFailure
from app.infrastructure.llm.providers.huggingface_provider import SPACE_ORIGIN, HuggingFaceProvider
from app.main import create_app
from conftest import admin_client
from test_access import browser

TOKEN = "hf_unitTestOnly"


def wire(monkeypatch, response):
    client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: client(transport=httpx.MockTransport(response), **kw))


def test_legacy_selection_falls_back_to_local_auto(monkeypatch, tmp_path):
    path = tmp_path / "providers.json"
    monkeypatch.setenv("RUNTIME_PROVIDER_CONFIG_PATH", str(path))
    monkeypatch.setenv("HF_TOKEN", TOKEN)
    monkeypatch.setenv("HF_SPACE_API_NAME", "/predict")
    path.write_text('{"selected_provider":"huggingface","execution_mode":"MANUAL"}', encoding="utf-8")
    app = create_app()
    config = {"provider": "huggingface", "execution_mode": "MANUAL"}
    assert browser(app).post("/provider/switch", json=config).status_code == 403
    admin = admin_client(app)
    status = admin.get("/provider/status").json()
    assert status["current_provider"] == "Ollama" and status["execution_mode"] == "AUTOMATIC"
    for route in ("/provider/test", "/provider/switch"):
        denied = admin.post(route, json=config)
        assert denied.status_code == 400
        assert TOKEN not in denied.text
    assert admin.post("/chat", json={"message": "2+2"}).json()["response"] == "4"
    assert "huggingface" in path.read_text()


def test_dormant_adapter_transport(monkeypatch):
    calls = []

    def response(request):
        calls.append(request.method)
        assert str(request.url).startswith(SPACE_ORIGIN + "/gradio_api/call/predict")
        assert request.headers["Authorization"] == f"Bearer {TOKEN}"
        if request.method == "POST":
            return httpx.Response(200, json={"event_id": "job-1"})
        return httpx.Response(200, headers={"content-type": "text/event-stream"},
                              text='event: heartbeat\ndata: null\n\nevent: complete\ndata: ["Hello.", {"output_tokens": 2}]\n\n')

    wire(monkeypatch, response)
    adapter = HuggingFaceProvider(TOKEN, "/predict")
    assert asyncio.run(adapter.generate_response("Hello")) == "Hello."
    assert adapter.usage == {"eval_count": 2}
    assert calls == ["POST", "GET"]


@pytest.mark.parametrize(("status", "failure"), [(401, ProviderFailure.INVALID_CREDENTIALS),
    (403, ProviderFailure.PERMISSION_DENIED), (404, ProviderFailure.HF_ENDPOINT_MISSING),
    (429, ProviderFailure.RATE_LIMITED), (503, ProviderFailure.HF_UNAVAILABLE), (302, ProviderFailure.REQUEST_FAILED)])
def test_http_error_is_sanitized_and_not_retried(monkeypatch, status, failure):
    calls = []

    def response(request):
        calls.append(request.url.host)
        return httpx.Response(status, headers={"Location": "https://example.com"}, text=TOKEN)

    wire(monkeypatch, response)
    with pytest.raises(LLMProviderDiagnosticError) as exc:
        asyncio.run(HuggingFaceProvider(TOKEN, "predict").generate_response("Hi"))
    assert exc.value.failure is failure and TOKEN not in str(exc.value)
    assert calls == ["darksoul144-orion-ai.hf.space"]


def test_zero_gpu_quota_error_event(monkeypatch):
    def response(request):
        if request.method == "POST":
            return httpx.Response(200, json={"event_id": "queued"})
        return httpx.Response(200, headers={"content-type": "text/event-stream"},
                              text=f'event: error\ndata: ["GPU quota exceeded {TOKEN}"]\n\n')

    wire(monkeypatch, response)
    with pytest.raises(LLMProviderDiagnosticError) as exc:
        asyncio.run(HuggingFaceProvider(TOKEN, "predict").generate_response("Hi"))
    assert exc.value.failure == ProviderFailure.RATE_LIMITED and TOKEN not in str(exc.value)
