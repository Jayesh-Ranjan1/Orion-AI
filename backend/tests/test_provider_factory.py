"""Purpose: verify provider factory and status behavior."""

import pytest

from app.core.config import Settings
from app.core.errors import LLMConfigurationError
from app.infrastructure.llm.factory import create_llm_provider, get_provider_status
from app.infrastructure.llm.providers.gemini_provider import GeminiProvider
from app.infrastructure.llm.providers.grok_provider import GrokProvider
from app.infrastructure.llm.providers.groq_provider import GroqProvider


def test_settings_defaults_to_groq_provider(monkeypatch) -> None:
    """Groq should be the default provider for new configuration."""
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    settings = Settings(_env_file=None)

    assert settings.llm_provider == "groq"
    assert settings.groq_base_url == "https://api.groq.com/openai/v1"


def test_provider_status_reports_groq_configuration_as_untested() -> None:
    """Groq status should reflect GROQ_API_KEY configuration."""
    settings = Settings(llm_provider="groq", groq_api_key="test-key", groq_model="groq-test")

    status = get_provider_status(settings)

    assert status.provider == "Groq"
    assert status.configured is True
    assert status.connected is False
    assert status.model == "groq-test"


def test_provider_status_reports_grok_configuration_as_untested() -> None:
    """Grok status should reflect XAI_API_KEY configuration."""
    settings = Settings(llm_provider="grok", xai_api_key="test-key", grok_model="grok-test")

    status = get_provider_status(settings)

    assert status.provider == "Grok"
    assert status.configured is True
    assert status.connected is False
    assert status.model == "grok-test"


def test_provider_status_reports_gemini_configuration_as_untested() -> None:
    """Gemini status should reflect GEMINI_API_KEY configuration."""
    settings = Settings(
        llm_provider="gemini",
        gemini_api_key="test-key",
        gemini_model="gemini-test",
    )

    status = get_provider_status(settings)

    assert status.provider == "Gemini"
    assert status.configured is True
    assert status.connected is False
    assert status.model == "gemini-test"


def test_factory_returns_groq_provider() -> None:
    """Factory should create Groq when LLM_PROVIDER is groq."""
    settings = Settings(llm_provider="groq", groq_api_key="test-key")

    provider = create_llm_provider(settings)

    assert isinstance(provider, GroqProvider)


def test_factory_returns_grok_provider() -> None:
    """Factory should create Grok when LLM_PROVIDER is grok."""
    settings = Settings(llm_provider="grok", xai_api_key="test-key")

    provider = create_llm_provider(settings)

    assert isinstance(provider, GrokProvider)


def test_factory_returns_gemini_provider() -> None:
    """Factory should create Gemini when LLM_PROVIDER is gemini."""
    settings = Settings(llm_provider="gemini", gemini_api_key="test-key")

    provider = create_llm_provider(settings)

    assert isinstance(provider, GeminiProvider)


def test_factory_rejects_invalid_provider() -> None:
    """Unsupported providers should fail with a configuration error."""
    settings = Settings(llm_provider="invalid")

    with pytest.raises(LLMConfigurationError):
        create_llm_provider(settings)



