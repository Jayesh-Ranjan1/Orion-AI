"""Purpose: verify runtime provider configuration and switching behavior."""

from pathlib import Path

import anyio

from app.core.config import Settings
from app.core.errors import LLMProviderError
from app.infrastructure.llm.config_manager import ProviderConfigManager
from app.infrastructure.llm.providers.groq_provider import GroqProvider


async def successful_probe(_provider) -> str:
    """Pretend a provider connection test succeeded without network access."""
    return "OK"


async def failed_probe(_provider) -> str:
    """Pretend a provider connection test failed without exposing provider details."""
    raise LLMProviderError("simulated provider failure with hidden details")


def build_manager(tmp_path: Path, probe=successful_probe) -> ProviderConfigManager:
    """Create a manager with isolated runtime persistence for tests."""
    settings = Settings(
        llm_provider="groq",
        groq_api_key="groq-default-key",
        groq_model="llama-test",
        runtime_provider_config_path=str(tmp_path / "runtime_provider.json"),
    )
    return ProviderConfigManager(settings=settings, connection_probe=probe)


def test_execution_mode_is_available_and_persisted(tmp_path: Path) -> None:
    """Execution mode should initialize and restore from runtime persistence."""
    config_path = tmp_path / "runtime_provider.json"
    config_path.write_text('{"execution_mode": "LOCAL_ONLY"}', encoding="utf-8")
    settings = Settings(
        llm_provider="groq",
        runtime_provider_config_path=str(config_path),
    )
    manager = ProviderConfigManager(settings=settings, connection_probe=successful_probe)

    assert manager.get_execution_mode() == "LOCAL_ONLY"
    assert manager.get_status().execution_mode == "LOCAL_ONLY"
    assert {status.execution_mode for status in manager.list_statuses()} == {"LOCAL_ONLY"}

    default_manager = build_manager(tmp_path / "default")

    assert default_manager.get_execution_mode() == "MANUAL"
    assert default_manager.get_status().execution_mode == "MANUAL"


def test_manager_lists_all_supported_providers_without_plaintext_keys(tmp_path: Path) -> None:
    """Provider configuration summaries should be safe for Developer Mode."""
    manager = build_manager(tmp_path)

    statuses = manager.list_statuses()

    assert {status.provider for status in statuses} == {"Gemini", "Groq", "Grok", "Ollama", "Hugging Face"}
    groq = next(status for status in statuses if status.provider == "Groq")
    assert groq.configured is True
    assert groq.connected is False
    assert groq.api_key_masked == "groq••••••••••••-key"
    assert "default" not in groq.api_key_masked


def test_successful_switch_activates_provider_and_persists_safely(tmp_path: Path) -> None:
    """A provider switch should persist only protected API key material."""
    config_path = tmp_path / "runtime_provider.json"
    manager = build_manager(tmp_path)

    result = anyio.run(
        manager.activate_provider,
        "gemini",
        "gemini-secret-key",
        "gemini-test-model",
    )

    assert result.success is True
    assert result.active_provider == "Gemini"
    assert result.status.connected is True
    assert manager.get_active_provider() == "gemini"

    saved_text = config_path.read_text(encoding="utf-8")
    assert "gemini-secret-key" not in saved_text
    assert "api_key_protected" in saved_text

    reloaded = ProviderConfigManager(
        settings=Settings(
            llm_provider="groq",
            runtime_provider_config_path=str(config_path),
        ),
        connection_probe=successful_probe,
    )
    assert reloaded.get_active_provider() == "gemini"
    assert reloaded.get_status().api_key_masked == "gemi••••••••••••-key"


def test_failed_switch_keeps_current_provider(tmp_path: Path) -> None:
    """A failed connection test must not replace the active provider."""
    manager = build_manager(tmp_path, probe=failed_probe)

    result = anyio.run(
        manager.activate_provider,
        "gemini",
        "gemini-secret-key",
        "gemini-test-model",
    )

    assert result.success is False
    assert result.active_provider == "Groq"
    assert result.status.connected is False
    assert manager.get_active_provider() == "groq"


def test_invalid_provider_returns_safe_failure(tmp_path: Path) -> None:
    """Unsupported providers should fail without mutating the active provider."""
    manager = build_manager(tmp_path)

    result = anyio.run(
        manager.activate_provider,
        "claude",
        "claude-secret-key",
        "claude-test-model",
    )

    assert result.success is False
    assert result.active_provider == "Groq"
    assert result.status.status == "AUTH_ERROR"
    assert result.status.provider == "claude"
    assert result.status.message == "Authentication failed. Check the API key and provider settings."
    assert manager.get_active_provider() == "groq"


def test_short_key_is_rejected_before_activation(tmp_path: Path) -> None:
    """Provider keys that are obviously invalid should not be activated."""
    manager = build_manager(tmp_path)

    result = anyio.run(manager.activate_provider, "grok", "short", "grok-test")

    assert result.success is False
    assert result.active_provider == "Groq"
    assert result.status.status == "AUTH_ERROR"
    assert result.status.connected is False
    assert manager.get_active_provider() == "groq"


def test_active_runtime_provider_is_used_for_future_llm_creation(tmp_path: Path) -> None:
    """ChatService dependencies can create the newly selected runtime provider."""
    manager = build_manager(tmp_path)

    anyio.run(
        manager.activate_provider,
        "groq",
        "new-groq-secret-key",
        "llama-runtime-model",
        "https://api.groq.com/openai/v1",
    )
    provider = manager.create_active_provider()

    assert isinstance(provider, GroqProvider)


def test_invalid_environment_provider_falls_back_to_groq(tmp_path: Path) -> None:
    """An invalid LLM_PROVIDER setting should not break provider status endpoints."""
    settings = Settings(
        llm_provider="invalid",
        runtime_provider_config_path=str(tmp_path / "runtime_provider.json"),
    )

    manager = ProviderConfigManager(settings=settings, connection_probe=successful_probe)

    assert manager.get_active_provider() == "groq"
    assert manager.get_status().provider == "Groq"
