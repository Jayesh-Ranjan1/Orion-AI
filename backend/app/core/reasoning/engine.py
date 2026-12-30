"""Purpose: coordinate parsing, module lookup, local execution, and fallback."""

from time import perf_counter

from app.core.reasoning.exceptions import NormalizationError, ParsingError, ReasoningModuleError
from app.core.reasoning.fallback import FallbackBuilder
from app.core.reasoning.intent import ReasoningIntent
from app.core.reasoning.logger import log_reasoning_execution
from app.core.reasoning.parser import TaskParser
from app.core.reasoning.registry import ReasoningModuleRegistry
from app.core.reasoning.result import ReasoningResult
from app.core.reasoning.task import ReasoningTask


class ComputationalReasoningEngine:
    """Local-first execution engine for deterministic computational reasoning."""

    _suggested_modules = {
        ReasoningIntent.ARITHMETIC.value: "ArithmeticModule",
        ReasoningIntent.SCIENTIFIC.value: "ScientificModule",
        ReasoningIntent.ALGEBRA.value: "AlgebraModule",
        ReasoningIntent.LINEAR_ALGEBRA.value: "LinearAlgebraModule",
        ReasoningIntent.STATISTICS.value: "StatisticsModule",
        ReasoningIntent.GEOMETRY.value: "GeometryModule",
        ReasoningIntent.CALCULUS.value: "CalculusModule",
    }

    def __init__(
        self,
        parser: TaskParser | None = None,
        registry: ReasoningModuleRegistry | None = None,
        fallback_builder: FallbackBuilder | None = None,
    ) -> None:
        """Create an engine with injectable parser, registry, and fallback builder."""
        self._parser = parser or TaskParser()
        self._registry = registry or ReasoningModuleRegistry.create_default()
        self._fallback_builder = fallback_builder or FallbackBuilder()

    def execute(self, prompt: str) -> ReasoningResult:
        """Attempt local reasoning and return a structured result or fallback."""
        started_at = perf_counter()
        task: ReasoningTask | None = None
        try:
            task = self._parser.parse(prompt)
            module = self._registry.find_module(task)
            if module is None:
                result = self._fallback_for_task(
                    task=task,
                    reason=f"No local module can execute intent '{task.intent}'.",
                    started_at=started_at,
                )
                log_reasoning_execution(task, result)
                return result

            result = module.execute(task)
            log_reasoning_execution(task, result)
            return result
        except (NormalizationError, ParsingError) as exc:
            return self._error_result(prompt, exc, started_at)
        except ReasoningModuleError as exc:
            if task is None:
                return self._error_result(prompt, exc, started_at)
            result = self._fallback_for_task(task=task, reason=str(exc), started_at=started_at)
            log_reasoning_execution(task, result)
            return result

    def _fallback_for_task(self, task: ReasoningTask, reason: str, started_at: float) -> ReasoningResult:
        """Create a structured fallback result for an unsupported local task."""
        duration_ms = int((perf_counter() - started_at) * 1000)
        return self._fallback_builder.build(
            task=task,
            reason=reason,
            suggested_module=self._suggested_modules.get(task.intent),
            processing_time_ms=duration_ms,
        )

    def _error_result(self, prompt: str, exc: Exception, started_at: float) -> ReasoningResult:
        """Return a structured fallback when parsing or normalization fails."""
        duration_ms = int((perf_counter() - started_at) * 1000)
        return ReasoningResult(
            success=False,
            module=None,
            answer=None,
            confidence=0.0,
            processing_time_ms=duration_ms,
            requires_llm=True,
            unsupported_reason=str(exc),
            remaining_problem=prompt,
            metadata={"error_type": exc.__class__.__name__},
        )
