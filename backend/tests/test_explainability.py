"""Purpose: verify Explainability and Observability Engine reports."""

import asyncio
import re

from app.core.errors import LLMProviderError

from app.core.explainability import ExplainabilityEngine
from app.core.hybrid_reasoning import HybridReasoningEngine, ReasoningMode


class FakeLLMExecutor:
    """Test LLM executor that records prompts and returns deterministic text."""

    def __init__(self) -> None:
        self.prompts: list[str] = []

    async def __call__(self, prompt: str) -> str:
        """Return a deterministic provider response."""
        self.prompts.append(prompt)
        return "Provider explanation."


def test_execution_id_generation_is_stable_shape() -> None:
    """EOE execution IDs should be unique and human-readable."""
    engine = ExplainabilityEngine()

    first = engine.next_execution_id()
    second = engine.next_execution_id()

    assert re.fullmatch(r"HRE-\d{4}-\d{6}", first)
    assert first != second


def test_local_execution_report_contains_timeline_metrics_and_confidence() -> None:
    """A local-only request should produce a complete EOE report."""
    result = asyncio.run(HybridReasoningEngine(llm_executor=FakeLLMExecutor()).execute("2 + 2"))
    report = result.explainability_report

    assert report is not None
    assert result.reasoning_mode is ReasoningMode.LOCAL_ONLY
    assert report.confidence == 100
    assert report.performance_metrics.local_tasks == 1
    assert report.performance_metrics.llm_tasks == 0
    assert report.performance_metrics.reasoning_modules_executed == 1
    assert report.token_analytics.original_prompt_size > 0
    assert report.token_analytics.estimated_tokens_saved > 0
    assert any(event.component == "Intent Analysis" for event in report.execution_timeline)
    assert any(event.component == "ArithmeticModule" for event in report.execution_timeline)
    assert report.trace.cre_modules_used == ["ArithmeticModule"]
    assert "deterministic computation" in report.reasoning_explanation


def test_hybrid_execution_report_tracks_llm_and_prompt_optimization() -> None:
    """A hybrid request should report local and provider execution transparently."""
    fake_llm = FakeLLMExecutor()
    prompt = "Find determinant of [[1,2],[3,4]] and explain it"
    result = asyncio.run(HybridReasoningEngine(llm_executor=fake_llm).execute(prompt))
    report = result.explainability_report

    assert report is not None
    assert result.reasoning_mode is ReasoningMode.HYBRID
    assert report.confidence == 95
    assert report.performance_metrics.local_tasks == 1
    assert report.performance_metrics.llm_tasks == 1
    assert report.trace.cre_modules_used == ["LinearAlgebraModule"]
    assert report.token_analytics.optimized_prompt_size > 0
    assert result.tokens_saved is True
    assert fake_llm.prompts[0] != prompt
    assert any(event.execution_type == "LLM" for event in report.execution_timeline)
    assert "local computation and language generation" in report.reasoning_explanation


def test_provider_failure_returns_friendly_explanation_record() -> None:
    """Provider failures inside HRE should become user-safe response text."""

    async def failing_llm(_: str) -> str:
        raise LLMProviderError("unexpected raw provider failure")

    result = asyncio.run(HybridReasoningEngine(llm_executor=failing_llm).execute("Write a poem"))

    assert result.handled is True
    assert result.response.startswith("Orion could not complete")
    assert result.explainability_report is not None
    assert result.explainability_report.confidence == 85
    assert result.explainability_report.trace.errors

