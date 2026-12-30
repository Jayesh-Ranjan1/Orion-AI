"""Purpose: coordinate chat requests without depending on a concrete LLM provider."""

from app.application.ports.llm import LLMProvider


class ChatService:
    """Application service for single-message chat completion."""

    def __init__(self, llm_provider: LLMProvider) -> None:
        self._llm_provider = llm_provider

    async def send_message(self, message: str) -> str:
        """Send a message to the configured LLM provider."""
        return await self._llm_provider.generate_response(message)

