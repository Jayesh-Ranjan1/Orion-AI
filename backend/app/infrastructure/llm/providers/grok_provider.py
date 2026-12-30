"""Purpose: implement the Grok LLM provider adapter."""

from app.core.errors import LLMConfigurationError
from app.infrastructure.llm.provider import BaseLLMProvider
from app.infrastructure.llm.providers.chat_completions import complete_chat


class GrokProvider(BaseLLMProvider):
    """Grok-backed implementation of the LLM provider contract."""

    def __init__(self, api_key: str | None, model: str, base_url: str) -> None:
        if not api_key:
            raise LLMConfigurationError("XAI_API_KEY is required for the Grok provider.")

        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")

    async def generate_response(self, message: str) -> str:
        """Generate text via the Grok chat completions API."""
        return await complete_chat(self._base_url, self._api_key, self._model, message)
