"""Purpose: verify the Sprint 9 Computational Reasoning Engine."""

import math

import pytest

from app.core.reasoning.engine import ComputationalReasoningEngine
from app.core.reasoning.exceptions import NormalizationError, UnsupportedOperation
from app.core.reasoning.fallback import FallbackBuilder
from app.core.reasoning.intent import IntentAnalyzer, ReasoningIntent
from app.core.reasoning.modules.arithmetic import ArithmeticModule
from app.core.reasoning.modules.scientific import ScientificModule
from app.core.reasoning.parser import PromptNormalizer, TaskParser
from app.core.reasoning.registry import ReasoningModuleRegistry
from app.core.reasoning.result import ReasoningResult
from app.core.reasoning.task import ReasoningTask


def test_reasoning_task_has_required_internal_language_fields() -> None:
    """ReasoningTask should carry the reusable CRE task contract."""
    task = ReasoningTask(
        original_prompt="What is 2+2?",
        normalized_prompt="2+2",
        intent=ReasoningIntent.ARITHMETIC.value,
        entities={"expression": "2+2"},
        operation="+",
        parameters={"expression": "2+2"},
    )

    assert task.id
    assert task.timestamp.tzinfo is not None
    assert task.intent == "arithmetic"
    assert task.parameters["expression"] == "2+2"


def test_reasoning_result_has_structured_local_and_fallback_fields() -> None:
    """ReasoningResult should support local execution and fallback requests."""
    result = ReasoningResult(success=True, module="ArithmeticModule", answer="4", confidence=0.99)

    assert result.success is True
    assert result.module == "ArithmeticModule"
    assert result.answer == "4"
    assert result.requires_llm is False


def test_prompt_normalizer_handles_unicode_and_common_math_tokens() -> None:
    """PromptNormalizer should produce deterministic text for downstream modules."""
    normalizer = PromptNormalizer()

    assert normalizer.normalize("  What is  12 \u00d7  9? ") == "12 * 9"
    assert normalizer.normalize("PLEASE calculate 18 \u00f7 3!") == "18 / 3"
    assert normalizer.normalize("Square root of \u221a144") == "square root of sqrt 144"
    assert normalizer.normalize("sin 90 degrees") == "sin 90 degree"


def test_prompt_normalizer_rejects_empty_prompt() -> None:
    """Empty prompts should raise a normalization error instead of crashing later."""
    with pytest.raises(NormalizationError):
        PromptNormalizer().normalize("   ")


def test_intent_analyzer_classifies_supported_reasoning_domains() -> None:
    """IntentAnalyzer should classify deterministic reasoning domains without AI."""
    analyzer = IntentAnalyzer()

    assert analyzer.analyze("2+2") is ReasoningIntent.ARITHMETIC
    assert analyzer.analyze("what is the second multiple of 2") is ReasoningIntent.ARITHMETIC
    assert analyzer.analyze("sin 90 degree") is ReasoningIntent.SCIENTIFIC
    assert analyzer.analyze("find determinant") is ReasoningIntent.LINEAR_ALGEBRA
    assert analyzer.analyze("differentiate x squared") is ReasoningIntent.CALCULUS
    assert analyzer.analyze("tell me a story") is ReasoningIntent.UNKNOWN


def test_task_parser_extracts_arithmetic_and_scientific_tasks() -> None:
    """TaskParser should convert natural language into structured math tasks."""
    parser = TaskParser()

    arithmetic = parser.parse("What is 15 * 7?")
    scientific = parser.parse("What is sin 90 degrees?")

    assert arithmetic.intent == ReasoningIntent.ARITHMETIC.value
    assert arithmetic.operation == "*"
    assert arithmetic.parameters["expression"] == "15*7"
    assert scientific.intent == ReasoningIntent.SCIENTIFIC.value
    assert scientific.operation == "sin"
    assert scientific.parameters == {"value": 90, "angle_unit": "degree"}


def test_parser_understands_natural_language_math() -> None:
    """Natural-language math should become structured local tasks."""
    parser = TaskParser()

    examples = {
        "Multiply 25 by 17": ("*", {"expression": "25*17"}),
        "What is the second multiple of 2?": ("multiple", {"base": 2, "ordinal": 2}),
        "Square root of 144": ("sqrt", {"value": 144}),
        "Cube of 12": ("cube", {"value": 12}),
        "Half of 900": ("half", {"value": 900}),
        "25 percent of 640": ("percentage_of", {"percent": 25, "value": 640}),
        "What is 15 factorial?": ("factorial", {"value": 15}),
    }

    for prompt, (operation, parameters) in examples.items():
        task = parser.parse(prompt)
        assert task.operation == operation
        assert task.parameters == parameters


def test_registry_auto_registers_reasoning_modules() -> None:
    """The default registry should auto-register available modules."""
    registry = ReasoningModuleRegistry.create_default()

    assert registry.module_names() == ["AlgebraModule", "ArithmeticModule", "LinearAlgebraModule", "ScientificModule"]
    assert registry.health()["ArithmeticModule"]["status"] == "ready"
    assert registry.health()["ScientificModule"]["status"] == "ready"
    assert registry.health()["AlgebraModule"]["status"] == "ready"
    assert registry.health()["LinearAlgebraModule"]["status"] == "ready"


def test_registry_finds_module_without_engine_knowing_implementation() -> None:
    """Registry should locate modules through the abstract can_handle contract."""
    registry = ReasoningModuleRegistry.create_default()

    assert registry.find_module(TaskParser().parse("2+2")).name() == "ArithmeticModule"
    assert registry.find_module(TaskParser().parse("sin 90 degrees")).name() == "ScientificModule"
    assert registry.find_module(TaskParser().parse("Solve 2x + 5 = 15")).name() == "AlgebraModule"
    assert registry.find_module(TaskParser().parse("Find determinant of [[1,2],[3,4]]")).name() == "LinearAlgebraModule"


def test_arithmetic_module_executes_supported_operations() -> None:
    """ArithmeticModule should handle production local arithmetic operations."""
    module = ArithmeticModule()
    parser = TaskParser()

    assert module.execute(parser.parse("2+2")).answer == "4"
    assert module.execute(parser.parse("9-4")).answer == "5"
    assert module.execute(parser.parse("6*7")).answer == "42"
    assert module.execute(parser.parse("8/2")).answer == "4"
    assert module.execute(parser.parse("2^8")).answer == "256"
    assert module.execute(parser.parse("40%3")).answer == "1"
    assert module.execute(parser.parse("Square root of 144")).answer == "12"
    assert module.execute(parser.parse("Cube root of 27")).answer == "3"
    assert module.execute(parser.parse("What is 5 factorial?")).answer == "120"
    assert module.execute(parser.parse("25 percent of 640")).answer == "160"
    assert module.execute(parser.parse("average of 2, 4 and 6")).answer == "4"
    assert module.execute(parser.parse("gcd of 24 and 18")).answer == "6"
    assert module.execute(parser.parse("lcm of 6 and 8")).answer == "24"
    assert module.execute(parser.parse("is 17 prime")).answer == "Yes"


def test_arithmetic_module_rejects_unsafe_or_invalid_math() -> None:
    """ArithmeticModule should convert unsafe arithmetic into module errors."""
    module = ArithmeticModule()

    with pytest.raises(UnsupportedOperation):
        module.execute(TaskParser().parse("8/0"))

    unsafe_task = ReasoningTask(
        original_prompt="unsafe",
        normalized_prompt="unsafe",
        intent=ReasoningIntent.ARITHMETIC.value,
        operation="+",
        parameters={"expression": "__import__('os').system('dir')"},
    )
    with pytest.raises(UnsupportedOperation):
        module.execute(unsafe_task)


def test_scientific_module_executes_supported_operations() -> None:
    """ScientificModule should solve deterministic scientific operations locally."""
    module = ScientificModule()
    parser = TaskParser()

    assert module.execute(parser.parse("sin 90 degrees")).answer == "1"
    assert module.execute(parser.parse("cos 0 degrees")).answer == "1"
    assert module.execute(parser.parse("tan 45 degrees")).answer == "1"
    assert module.execute(parser.parse("log 1000")).answer == "3"
    assert module.execute(parser.parse("ln 1")).answer == "0"
    assert module.execute(parser.parse("exp 0")).answer == "1"
    assert module.execute(parser.parse("180 degrees to radians")).answer == f"{math.pi:.12g}"
    assert module.execute(parser.parse("e squared")).answer == f"{math.e**2:.12g}"


def test_fallback_builder_creates_structured_llm_request() -> None:
    """FallbackBuilder should request outer-layer LLM handling without invoking it."""
    task = TaskParser().parse("Find determinant of a matrix")
    result = FallbackBuilder().build(task, "No local module exists.", "LinearAlgebraModule", 3)

    assert result.success is False
    assert result.requires_llm is True
    assert result.remaining_problem == "Find determinant of a matrix"
    assert result.module == "LinearAlgebraModule"


def test_engine_executes_arithmetic_and_scientific_locally() -> None:
    """ComputationalReasoningEngine should solve supported math locally."""
    engine = ComputationalReasoningEngine()

    arithmetic = engine.execute("What is 58 / 2?")
    scientific = engine.execute("sin(90 degrees)")

    assert arithmetic.success is True
    assert arithmetic.module == "ArithmeticModule"
    assert arithmetic.answer == "29"
    assert arithmetic.requires_llm is False
    assert scientific.success is True
    assert scientific.module == "ScientificModule"
    assert scientific.answer == "1"
    assert scientific.requires_llm is False


def test_engine_returns_fallback_for_future_reasoning_modules() -> None:
    """Unsupported domains should become structured fallbacks, not provider calls."""
    result = ComputationalReasoningEngine().execute("Find determinant of this matrix")

    assert result.success is False
    assert result.requires_llm is True
    assert result.module == "LinearAlgebraModule"
    assert result.remaining_problem == "Find determinant of this matrix"


def test_engine_returns_fallback_for_unknown_intent() -> None:
    """Unknown prompts should remain structured and provider-agnostic."""
    result = ComputationalReasoningEngine().execute("Explain recursion")

    assert result.success is False
    assert result.requires_llm is True
    assert result.module is None
    assert result.remaining_problem == "Explain recursion"

