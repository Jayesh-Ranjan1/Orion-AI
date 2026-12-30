"""Purpose: verify the Hybrid Reasoning Engine orchestration layer."""

import asyncio

from app.core.hybrid_reasoning.decomposer import TaskDecomposer
from app.core.hybrid_reasoning.engine import HybridReasoningEngine
from app.core.hybrid_reasoning.models import ReasoningMode, TaskExecutionType
from app.core.hybrid_reasoning.planner import ExecutionPlanner
from app.core.reasoning.result import ReasoningResult


class FakeLLMExecutor:
    """Callable test LLM executor that records minimal prompts."""

    def __init__(self) -> None:
        self.prompts: list[str] = []

    async def __call__(self, prompt: str) -> str:
        """Return a deterministic provider-like response."""
        self.prompts.append(prompt)
        if "poem" in prompt.lower():
            return "A short Orion poem."
        if "summarize" in prompt.lower():
            return "Summary generated."
        if "explain" in prompt.lower() or "significance" in prompt.lower():
            return "Explanation generated."
        return "Provider response."


class FailingCRE:
    """CRE double that forces local fallback recovery."""

    def execute(self, prompt: str) -> ReasoningResult:
        """Return a failed local result."""
        return ReasoningResult(
            success=False,
            module="ArithmeticModule",
            answer=None,
            requires_llm=True,
            unsupported_reason="forced local failure",
            remaining_problem=prompt,
        )


def test_decomposer_splits_hybrid_prompt_with_dependency() -> None:
    """Hybrid prompts should become local and dependent LLM subtasks."""
    tasks = TaskDecomposer().decompose("Find determinant of [[1,2],[3,4]] and explain it")

    assert len(tasks) == 2
    assert tasks[0].execution_type is TaskExecutionType.LOCAL
    assert tasks[0].operation == "determinant"
    assert tasks[1].execution_type is TaskExecutionType.LLM
    assert tasks[1].operation == "explanation"
    assert tasks[1].depends_on == [tasks[0].id]


def test_planner_respects_dependency_order_and_deduplicates() -> None:
    """ExecutionPlanner should order dependencies before dependent tasks."""
    tasks = TaskDecomposer().decompose("Solve 2x + 5 = 15 and explain it")
    planned = ExecutionPlanner().plan([tasks[1], tasks[0], tasks[1]])

    assert planned == [tasks[0], tasks[1]]


def test_hre_executes_pure_local_request_without_llm() -> None:
    """Pure deterministic prompts should execute only through CRE."""
    fake_llm = FakeLLMExecutor()
    result = asyncio.run(HybridReasoningEngine(llm_executor=fake_llm).execute("2 + 2"))

    assert result.handled is True
    assert result.response == "4"
    assert result.reasoning_mode is ReasoningMode.LOCAL_ONLY
    assert result.local_tasks == 1
    assert result.llm_tasks == 0
    assert fake_llm.prompts == []


def test_hre_executes_pure_llm_request() -> None:
    """Pure language generation prompts should route to the provider path."""
    fake_llm = FakeLLMExecutor()
    result = asyncio.run(HybridReasoningEngine(llm_executor=fake_llm).execute("Write a poem about Orion"))

    assert result.handled is True
    assert result.response == "A short Orion poem."
    assert result.reasoning_mode is ReasoningMode.LLM_ONLY
    assert result.local_tasks == 0
    assert result.llm_tasks == 1
    assert fake_llm.prompts == ["Write a poem about Orion"]


def test_hre_executes_hybrid_request_with_minimal_prompt() -> None:
    """Hybrid prompts should compute locally and send only needed context to the LLM."""
    fake_llm = FakeLLMExecutor()
    prompt = "Find determinant of [[1,2],[3,4]] and explain it"
    result = asyncio.run(HybridReasoningEngine(llm_executor=fake_llm).execute(prompt))

    assert result.reasoning_mode is ReasoningMode.HYBRID
    assert result.local_tasks == 1
    assert result.llm_tasks == 1
    assert result.tokens_saved is True
    assert result.execution_order == ["determinant", "explanation"]
    assert "Determinant:" in result.response
    assert "Explanation:" in result.response
    assert fake_llm.prompts[0] != prompt
    assert "determinant was computed locally as -2" in fake_llm.prompts[0]


def test_hre_handles_multi_step_symbolic_request() -> None:
    """Symbolic local work should feed dependent language tasks."""
    fake_llm = FakeLLMExecutor()
    result = asyncio.run(HybridReasoningEngine(llm_executor=fake_llm).execute("Solve x\u00b2-5x+6=0 and explain why quadratic equations have two roots"))

    assert result.reasoning_mode is ReasoningMode.HYBRID
    assert result.local_tasks == 1
    assert result.llm_tasks == 1
    assert result.records[0].module == "AlgebraModule"
    assert result.records[0].used_llm is False
    assert result.records[1].used_llm is True


def test_hre_recovers_from_cre_failure_with_provider_fallback() -> None:
    """A local failure should recover through the provider path and report fallback usage."""
    fake_llm = FakeLLMExecutor()
    result = asyncio.run(HybridReasoningEngine(llm_executor=fake_llm, cre=FailingCRE()).execute("2 + 2"))

    assert result.reasoning_mode is ReasoningMode.LLM_ONLY
    assert result.fallback_used is True
    assert result.llm_tasks == 1
    assert result.records[0].fallback_used is True
    assert "forced local failure" in fake_llm.prompts[0]
