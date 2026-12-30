"""Purpose: verify provider status API behavior."""

from conftest import admin_client

from app.core.config import Settings
from app.core.errors import LLMProviderDiagnosticError, ProviderFailure
from app.infrastructure.llm.config_manager import ProviderConfigManager
from app.interfaces.http.dependencies import get_provider_config_manager
from app.main import create_app


def test_retired_grok_selection_is_local_and_cannot_be_reactivated(monkeypatch, tmp_path):
    path = tmp_path / "runtime.json"
    saved = '{"selected_provider":"xai","execution_mode":"MANUAL","providers":{"grok":{"model":"legacy"}}}'
    path.write_text(saved, encoding="utf-8")
    monkeypatch.setenv("RUNTIME_PROVIDER_CONFIG_PATH", str(path))
    with admin_client(create_app()) as client:
        status = client.get("/provider/status").json()
        assert status["current_provider"] == "Ollama"
        assert status["execution_mode"] == "AUTOMATIC"
        for route in ("/provider/test", "/provider/switch"):
            assert client.post(route, json={"provider": "grok"}).status_code == 400
        assert client.post("/chat", json={"message": "2+2"}).json()["response"] == "4"
    assert path.read_text(encoding="utf-8") == saved


def test_provider_switch_preserves_mode_unless_successfully_changed(tmp_path) -> None:
    """Switches keep the mode by default and reject failed updates without writing."""
    async def probe(provider):
        if provider is not None and fail:
            raise LLMProviderDiagnosticError(ProviderFailure.BILLING_RESTRICTED)
        return "OK"

    path = tmp_path / "runtime.json"
    settings = Settings(llm_provider="gemini", provider_execution_mode="MANUAL")
    fail = False
    manager = ProviderConfigManager(settings, config_path=path, connection_probe=probe)
    app = create_app()
    app.dependency_overrides[get_provider_config_manager] = lambda: manager
    with admin_client(app) as client:
        response = client.post("/provider/switch", json={"provider": "groq", "api_key": "test-groq-key"})
        assert response.status_code == 200
        assert response.json()["success"] is True
        assert response.json()["execution_mode"] == "MANUAL"
        saved = path.read_bytes()

        fail = True
        request = {"provider": "gemini", "api_key": "test-gemini-key", "execution_mode": "AUTOMATIC"}
        response = client.post("/provider/switch", json=request)
        assert response.status_code == 200
        assert response.json()["success"] is False
        assert ProviderFailure.BILLING_RESTRICTED.value in response.json()["message"]
        assert response.json()["active_provider"] == "Groq"
        assert response.json()["execution_mode"] == "MANUAL"
        assert path.read_bytes() == saved

        fail = False
        response = client.post("/provider/switch", json=request)
        assert response.status_code == 200
        assert response.json()["success"] is True
        assert response.json()["execution_mode"] == "AUTOMATIC"
        assert ProviderConfigManager(settings, config_path=path).get_execution_mode() == "AUTOMATIC"


def test_provider_status_groq_without_key(monkeypatch, tmp_path) -> None:
    """Provider status should report unconfigured Groq without creating a provider."""
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("GROQ_MODEL", "groq-test")
    monkeypatch.setenv("RUNTIME_PROVIDER_CONFIG_PATH", str(tmp_path / "runtime_provider.json"))
    client = admin_client(create_app())

    response = client.get("/provider/status")

    assert response.status_code == 200
    body = response.json()
    assert body["current_provider"] == "Groq"
    assert body["configured"] is False
    assert body["connected"] is False
    assert body["model"] == "groq-test"
    assert body["status"] == "NOT_CONFIGURED"
    assert body["execution_mode"] == "MANUAL"
    assert body["api_key_masked"] is None


def test_provider_status_groq_with_key_is_untested(monkeypatch, tmp_path) -> None:
    """Provider status should separate configured from connected state."""
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "test-key-value")
    monkeypatch.setenv("GROQ_MODEL", "groq-test")
    monkeypatch.setenv("RUNTIME_PROVIDER_CONFIG_PATH", str(tmp_path / "runtime_provider.json"))
    client = admin_client(create_app())

    response = client.get("/provider/status")

    assert response.status_code == 200
    body = response.json()
    assert body["current_provider"] == "Groq"
    assert body["configured"] is True
    assert body["connected"] is False
    assert body["model"] == "groq-test"
    assert body["status"] == "OFFLINE"
    assert body["api_key_masked"] == "test••••••••••••alue"


def test_provider_status_gemini_with_key_is_untested(monkeypatch, tmp_path) -> None:
    """Provider status should change when only LLM_PROVIDER and key variables change."""
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-value")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test")
    monkeypatch.setenv("RUNTIME_PROVIDER_CONFIG_PATH", str(tmp_path / "runtime_provider.json"))
    client = admin_client(create_app())

    response = client.get("/provider/status")

    assert response.status_code == 200
    body = response.json()
    assert body["current_provider"] == "Gemini"
    assert body["configured"] is True
    assert body["connected"] is False
    assert body["model"] == "gemini-test"
    assert body["status"] == "OFFLINE"


def test_provider_config_endpoint_returns_safe_provider_summaries(monkeypatch, tmp_path) -> None:
    """Developer Mode should receive safe provider config without raw keys."""
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "test-key-value")
    monkeypatch.setenv("RUNTIME_PROVIDER_CONFIG_PATH", str(tmp_path / "runtime_provider.json"))
    client = admin_client(create_app())

    response = client.get("/provider/config")

    assert response.status_code == 200
    body = response.json()
    assert body["active_provider"] == "Groq"
    assert body["execution_mode"] == "MANUAL"
    assert {provider["provider"] for provider in body["providers"]} == {"Gemini", "Groq", "Ollama"}
    assert {provider["execution_mode"] for provider in body["providers"]} == {"MANUAL"}
    assert "test-key-value" not in response.text


def test_router_status_reports_execution_mode(monkeypatch, tmp_path) -> None:
    """Router status should use the same initialized execution mode as provider status."""
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("RUNTIME_PROVIDER_CONFIG_PATH", str(tmp_path / "runtime_provider.json"))
    client = admin_client(create_app())

    response = client.get("/router/status")

    assert response.status_code == 200
    assert response.json()["execution_mode"] == "MANUAL"
