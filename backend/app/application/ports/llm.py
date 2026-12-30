"""Purpose: expose the LLM provider contract used by application services."""

from app.infrastructure.llm.provider import BaseLLMProvider


LLMProvider = BaseLLMProvider
