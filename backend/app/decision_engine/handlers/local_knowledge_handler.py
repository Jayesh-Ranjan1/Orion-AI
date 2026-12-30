"""Purpose: answer common Orion questions locally without using an LLM."""


class LocalKnowledgeHandler:
    """Handler for predefined Orion knowledge responses."""

    calls_llm = False

    _responses = {
        "who are you": "I am Orion AI, a local-first mission routing system built to solve simple tasks before using an LLM.",
        "what is orion": "Orion is an AI orchestration project that routes each mission through the fastest suitable path: local processing first, providers only when needed.",
        "who made you": "I was built as part of the Orion AI software engineering project.",
        "what can you do": "I can handle greetings, local calculations, predefined Orion knowledge, and route complex requests to the configured LLM provider.",
        "how do you work": "I classify each request, choose the cheapest capable handler, and only call an LLM when local processing cannot answer safely.",
        "what is mission control": "Mission Control is Orion's interface for launching requests and viewing how each mission was routed.",
    }

    async def handle(self, message: str) -> str:
        """Return a local template response for known Orion questions."""
        return self._responses.get(message, "I do not have a local answer for that yet.")