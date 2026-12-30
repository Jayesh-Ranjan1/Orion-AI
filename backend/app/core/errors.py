"""Purpose: define application-level exceptions for predictable API error handling."""

from enum import StrEnum


class ApplicationError(Exception):
    """Base class for expected application errors."""


class LLMConfigurationError(ApplicationError):
    """Raised when the selected LLM provider is not configured correctly."""


class LLMProviderError(ApplicationError):
    """Raised when the selected LLM provider cannot complete a request."""


class ProviderFailure(StrEnum):
    """Fixed diagnostics that are safe to return to API clients."""

    INVALID_CREDENTIALS = "Invalid provider credentials. Check the API key."
    PERMISSION_DENIED = "Provider permission denied. Check project access and API key restrictions."
    BILLING_RESTRICTED = "Provider billing or credits restriction. Check the provider account's credits and spending limits."
    MODEL_UNAVAILABLE = "Model unavailable for this API version or project. Check the provider's model list."
    RATE_LIMITED = "Provider rate limit or quota exceeded. Check usage limits before retrying."
    INVALID_REQUEST = "Provider rejected the request. Check the model and request settings."
    TIMEOUT = "Provider request timed out. Check your connection and retry."
    NETWORK_UNAVAILABLE = "Provider network unavailable. Check your connection, DNS, or proxy settings."
    REQUEST_FAILED = "Provider request failed. Retry or check the provider's service status."
    HF_ENDPOINT_MISSING = "Private Space or Gradio endpoint not accessible. Check token access and View API."
    HF_UNAVAILABLE = "Hugging Face Space unavailable. Check runtime state and retry later."
    HF_QUEUE = "Hugging Face Space queue rejected the request. Retry later."
    OLLAMA_UNAVAILABLE = "Ollama server unavailable. Start Ollama on this computer and retry."
    NO_LOCAL_MODELS = "No eligible local Ollama models are installed."
    LOCAL_MODEL_MISSING = "Selected Ollama model is not installed locally or is cloud-backed."
    INSUFFICIENT_RESOURCES = "Ollama has insufficient memory to run this model. Select a smaller local model."


class LLMProviderDiagnosticError(LLMProviderError):
    """Carry a fixed diagnostic without storing upstream error text."""

    def __init__(self, failure: ProviderFailure) -> None:
        self.failure = failure
        super().__init__(failure.value)

