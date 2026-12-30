"""Purpose: define the base interface and safe metadata contracts for LLM providers."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import StrEnum


class ProviderConnectionState(StrEnum):
    """Connection state for a configured provider."""

    NOT_CONFIGURED = "NOT_CONFIGURED"
    CONNECTING = "CONNECTING"
    ONLINE = "ONLINE"
    OFFLINE = "OFFLINE"
    AUTH_ERROR = "AUTH_ERROR"
    ERROR = "ERROR"


@dataclass(frozen=True)
class LLMProviderConfig:
    """Runtime configuration for a provider adapter."""

    provider: str
    model: str
    api_key: str | None = field(default=None, repr=False)
    base_url: str | None = None


@dataclass(frozen=True)
class ProviderStatus:
    """Safe provider status returned to API clients."""

    provider: str
    configured: bool
    connected: bool
    model: str
    status: str = ProviderConnectionState.NOT_CONFIGURED.value
    execution_mode: str = "MANUAL"
    base_url: str | None = None
    api_key_masked: str | None = None
    last_tested_at: str | None = None
    latency_ms: int | None = None
    message: str | None = None


class BaseLLMProvider(ABC):
    """Abstract base class for provider-specific LLM adapters."""

    @abstractmethod
    async def generate_response(self, message: str) -> str:
        """Generate a response for a user message."""
