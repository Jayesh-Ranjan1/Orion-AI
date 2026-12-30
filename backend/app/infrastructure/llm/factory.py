"""Purpose: create and inspect LLM provider adapters from application settings."""

from app.core.config import Settings, get_settings
from app.core.errors import LLMConfigurationError
from app.infrastructure.llm.provider import (
    BaseLLMProvider,
    LLMProviderConfig,
    ProviderConnectionState,
    ProviderStatus,
)
from app.infrastructure.llm.providers.gemini_provider import GeminiProvider
from app.infrastructure.llm.providers.grok_provider import GrokProvider
from app.infrastructure.llm.providers.groq_provider import GroqProvider
from app.infrastructure.llm.providers.huggingface_provider import SPACE_MODEL, HuggingFaceProvider
from app.infrastructure.llm.providers.ollama_provider import DEFAULT_OLLAMA_URL, OllamaProvider


DISPLAY_NAMES = {
    "ollama": "Ollama",
    "gemini": "Gemini",
    "groq": "Groq",
    "grok": "Grok",
    "huggingface": "Hugging Face",
}


def create_llm_provider(settings: Settings) -> BaseLLMProvider:
    """Create the environment-configured LLM provider for backward compatibility."""
    return create_llm_provider_from_config(provider_config_from_settings(settings))


def create_llm_provider_from_config(config: LLMProviderConfig) -> BaseLLMProvider:
    """Create a concrete LLM provider from runtime configuration."""
    provider_name = normalize_provider_name(config.provider)

    if provider_name == "ollama":
        return OllamaProvider(config.model, config.base_url or DEFAULT_OLLAMA_URL)

    if provider_name == "huggingface":
        return HuggingFaceProvider(config.api_key, get_settings().hf_space_api_name)

    if provider_name == "groq":
        return GroqProvider(
            api_key=config.api_key,
            model=config.model,
            base_url=config.base_url or "https://api.groq.com/openai/v1",
        )

    if provider_name == "grok":
        return GrokProvider(
            api_key=config.api_key,
            model=config.model,
            base_url=config.base_url or "https://api.x.ai/v1",
        )

    if provider_name == "gemini":
        return GeminiProvider(api_key=config.api_key, model=config.model)

    raise LLMConfigurationError(f"Unsupported LLM provider: {config.provider}")


def provider_config_from_settings(settings: Settings) -> LLMProviderConfig:
    """Build a runtime provider config from environment settings."""
    provider_name = normalize_provider_name(settings.llm_provider)

    if provider_name == "ollama":
        return LLMProviderConfig("ollama", settings.ollama_model, base_url=DEFAULT_OLLAMA_URL)

    if provider_name == "huggingface":
        return LLMProviderConfig("huggingface", SPACE_MODEL, api_key=settings.hf_token.get_secret_value()
                                 if settings.hf_token else None)

    if provider_name == "groq":
        return LLMProviderConfig(
            provider="groq",
            api_key=settings.groq_api_key,
            model=settings.groq_model,
            base_url=settings.groq_base_url,
        )

    if provider_name == "grok":
        return LLMProviderConfig(
            provider="grok",
            api_key=settings.active_xai_api_key,
            model=settings.grok_model,
            base_url=settings.grok_base_url,
        )

    if provider_name == "gemini":
        return LLMProviderConfig(
            provider="gemini",
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
        )

    return LLMProviderConfig(provider=settings.llm_provider, api_key=None, model="Unknown")


def get_provider_status(settings: Settings) -> ProviderStatus:
    """Return safe environment provider status without making an LLM request."""
    config = provider_config_from_settings(settings)
    provider_name = normalize_provider_name(config.provider)
    configured = bool(config.model) if provider_name == "ollama" else bool(config.api_key)
    display_name = DISPLAY_NAMES.get(provider_name, config.provider)
    status = ProviderConnectionState.OFFLINE if configured else ProviderConnectionState.NOT_CONFIGURED
    message = "Connection has not been tested." if configured else "Provider API key is not configured."
    if provider_name == "ollama" and not configured:
        message = "Select an installed Ollama model."

    return ProviderStatus(
        provider=display_name,
        configured=configured,
        connected=False,
        model=config.model,
        status=status.value,
        base_url=config.base_url,
        api_key_masked=None if provider_name == "huggingface" else mask_api_key(config.api_key),
        message=message,
    )


def normalize_provider_name(provider_name: str) -> str:
    """Normalize provider names from environment variables and runtime requests."""
    normalized = provider_name.lower().strip()
    if normalized == "hugging face":
        return "huggingface"
    if normalized in {"xai", "x-ai", "xai/grok", "xai_grok"}:
        return "grok"
    return normalized


def provider_display_name(provider_name: str) -> str:
    """Return display name for a normalized provider."""
    return DISPLAY_NAMES.get(normalize_provider_name(provider_name), provider_name)


def mask_api_key(api_key: str | None) -> str | None:
    """Return a safe masked representation of a provider API key."""
    if not api_key:
        return None
    if len(api_key) <= 8:
        return "Configured"
    return f"{api_key[:4]}{'•' * 12}{api_key[-4:]}"
