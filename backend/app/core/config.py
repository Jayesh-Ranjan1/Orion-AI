"""Purpose: centralize environment-driven backend configuration."""

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, SecretStr

from app.core.environment import load_environment


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env files."""

    app_name: str = "Orion AI"
    app_version: str = "1.0.0"
    environment: str = "development"
    database_url: str = "sqlite+aiosqlite:///./orion_ai.sqlite3"
    llm_provider: str = "groq"
    xai_api_key: str | None = None
    grok_api_key: str | None = None
    grok_model: str = "grok-3-mini"
    grok_base_url: str = "https://api.x.ai/v1"
    groq_api_key: str | None = None
    groq_model: str = "llama-3.1-8b-instant"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.0-flash"
    ollama_model: str = ""
    cache_ttl_seconds: int = 86400
    runtime_provider_config_path: str | None = None
    provider_execution_mode: str = "MANUAL"
    admin_password_hash: SecretStr | None = None
    session_cookie_secure: bool = True
    visitor_model: str = ""
    hf_token: SecretStr | None = None
    hf_space_api_name: str = ""
    searxng_url: str = ""
    web_trusted_domains: str = ""
    chat_requests_per_minute: int = Field(default=30, ge=1, le=600)
    chat_queue_size: int = Field(default=3, ge=0, le=16)
    chat_timeout_seconds: int = Field(default=120, ge=1, le=300)
    chat_input_chars: int = Field(default=4000, ge=1, le=16000)
    chat_output_chars: int = Field(default=12000, ge=1, le=64000)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def active_xai_api_key(self) -> str | None:
        """Return XAI_API_KEY with backward compatibility for older GROK_API_KEY files."""
        return self.xai_api_key or self.grok_api_key


def get_settings() -> Settings:
    """Return settings loaded from environment variables and .env files."""
    load_environment()
    return Settings()

