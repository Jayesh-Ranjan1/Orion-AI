"""Purpose: respond to greetings locally without using an LLM."""


class GreetingHandler:
    """Handler for simple greeting messages."""

    calls_llm = False

    async def handle(self, message: str) -> str:
        """Return a friendly local greeting response."""
        return "Hello! How can I help you today?"
