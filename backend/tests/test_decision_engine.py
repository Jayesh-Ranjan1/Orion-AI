"""Purpose: verify Decision Engine routing and local handlers."""

import asyncio

from app.decision_engine.decision_engine import DecisionEngine
from app.decision_engine.handlers.computational_reasoning_handler import ComputationalReasoningHandler
from app.decision_engine.handlers.greeting_handler import GreetingHandler
from app.decision_engine.handlers.local_knowledge_handler import LocalKnowledgeHandler
from app.decision_engine.intent_detector import Intent, IntentDetector


class FakeLLMHandler:
    """Test handler that records LLM fallback calls."""

    calls_llm = True
    provider_name = "Test Provider"

    def __init__(self) -> None:
        self.calls: list[str] = []

    async def handle(self, message: str) -> str:
        """Return a fake LLM response."""
        self.calls.append(message)
        return "fake llm response"


def build_engine(fake_llm_handler: FakeLLMHandler) -> DecisionEngine:
    """Build a Decision Engine with test handlers."""
    return DecisionEngine(
        intent_detector=IntentDetector(),
        handlers={
            Intent.GREETING: GreetingHandler(),
            Intent.CALCULATOR: ComputationalReasoningHandler(),
            Intent.LOCAL_KNOWLEDGE: LocalKnowledgeHandler(),
            Intent.GENERAL: fake_llm_handler,
        },
    )


def test_greeting_uses_local_handler() -> None:
    """Greetings should not call the LLM handler."""
    fake_llm_handler = FakeLLMHandler()
    engine = build_engine(fake_llm_handler)

    result = asyncio.run(engine.answer("Hello"))

    assert result.response == "Hello! How can I help you today?"
    assert result.insight.intent == "Greeting"
    assert result.insight.handler == "GreetingHandler"
    assert result.insight.provider == "Local"
    assert result.insight.used_llm is False
    assert result.insight.cre_used is False
    assert fake_llm_handler.calls == []


def test_calculation_uses_cre_handler() -> None:
    """Simple arithmetic should be solved through CRE without calling the LLM."""
    fake_llm_handler = FakeLLMHandler()
    engine = build_engine(fake_llm_handler)

    result = asyncio.run(engine.answer("15 * 7"))

    assert result.response == "105"
    assert result.insight.intent == "Calculator"
    assert result.insight.handler == "ComputationalReasoningHandler"
    assert result.insight.provider == "Local"
    assert result.insight.used_llm is False
    assert result.insight.cre_used is True
    assert result.insight.reasoning_module == "ArithmeticModule"
    assert result.insight.operation == "*"
    assert fake_llm_handler.calls == []


def test_natural_language_calculation_uses_cre_handler() -> None:
    """Natural language math should be handled by CRE locally."""
    fake_llm_handler = FakeLLMHandler()
    engine = build_engine(fake_llm_handler)

    examples = {
        "What's 58 * 4?": "232",
        "Calculate 75+25": "100",
        "Can you solve 18/3?": "6",
        "How much is 48 x 12?": "576",
        "Find the value of 8^4.": "4096",
        "Please calculate 125 / 5.": "25",
        "What is 58 multiplied by 4?": "232",
        "What is the second multiple of 2?": "4",
        "Square root of 144": "12",
        "sin(90 degrees)": "1",
    }

    for message, expected in examples.items():
        result = asyncio.run(engine.answer(message))
        assert result.response == expected
        assert result.insight.handler == "ComputationalReasoningHandler"
        assert result.insight.cre_used is True
        assert result.insight.used_llm is False

    assert fake_llm_handler.calls == []


def test_local_knowledge_uses_local_handler() -> None:
    """Known Orion questions should be answered locally."""
    fake_llm_handler = FakeLLMHandler()
    engine = build_engine(fake_llm_handler)

    result = asyncio.run(engine.answer("Who are you?"))

    assert "Orion AI" in result.response
    assert result.insight.intent == "Local Knowledge"
    assert result.insight.handler == "LocalKnowledgeHandler"
    assert result.insight.provider == "Local"
    assert result.insight.used_llm is False
    assert result.insight.cre_used is False
    assert fake_llm_handler.calls == []


def test_general_request_uses_llm_handler() -> None:
    """General requests should fall through to the LLM handler."""
    fake_llm_handler = FakeLLMHandler()
    engine = build_engine(fake_llm_handler)

    result = asyncio.run(engine.answer("Explain recursion in C++"))

    assert result.response == "fake llm response"
    assert result.insight.intent == "General"
    assert result.insight.handler == "FakeLLMHandler"
    assert result.insight.provider == "Test Provider"
    assert result.insight.used_llm is True
    assert result.insight.cre_used is False
    assert fake_llm_handler.calls == ["Explain recursion in C++"]
