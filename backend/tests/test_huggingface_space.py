"""Exercise private Space transport and Orion's administrator boundary."""

import asyncio

import httpx
import pytest

from app.core.errors import LLMProviderDiagnosticError, ProviderFailure
from app.infrastructure.llm.providers.huggingface_provider import SPACE_MODEL, SPACE_ORIGIN, HuggingFaceProvider
from app.main import create_app
from conftest import admin_client
from test_access import browser

TOKEN = "hf_unitTestOnly"


def wire(monkeypatch, response):
    client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: client(transport=httpx.MockTransport(response), **kw))


def test_manual_generation_and_no_token_exposure(monkeypatch, tmp_path):
    path = tmp_path / "providers.json"
    monkeypatch.setenv("RUNTIME_PROVIDER_CONFIG_PATH", str(path))
    monkeypatch.setenv("HF_TOKEN", TOKEN)
    monkeypatch.setenv("HF_SPACE_API_NAME", "/predict")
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
    app = create_app()
    visitor = browser(app)
    config = {"provider": "huggingface", "execution_mode": "MANUAL"}
    assert visitor.post("/provider/switch", json=config).status_code == 403
    admin = admin_client(app)
    assert admin.post("/provider/test", json={**config, "api_key": TOKEN}).status_code == 400
    assert admin.post("/provider/test", json={**config, "base_url": "https://example.com"}).status_code == 400
    assert admin.post("/provider/switch", json={**config, "execution_mode": "AUTOMATIC"}).status_code == 400
    assert calls == []
    activated = admin.post("/provider/switch", json=config)
    assert activated.json()["success"]
    assert TOKEN not in activated.text and TOKEN not in path.read_text()
    assert admin.post("/chat", json={"message": "2+2"}).json()["response"] == "4"
    report = admin.post("/chat", json={"message": "Explain gravity"}).json()["orion_insight"]
    assert report["selected_model"] == SPACE_MODEL
    assert report["actual_tokens"] == {"eval_count": 2}
    assert report["inference_latency_ms"] is not None
    assert calls == ["POST", "GET", "POST", "GET"]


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
