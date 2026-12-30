"""Purpose: build deterministic explainability reports for Orion executions."""

from collections.abc import Sequence
from datetime import UTC, datetime
import logging
import math
from time import perf_counter

from app.core.explainability.models import (
    ExecutionEvent,
    ExecutionEventStatus,
    ExecutionEventType,
    ExecutionTrace,
    ExplainabilityReport,
    PerformanceMetrics,
    TokenAnalytics,
    utc_now_iso,
)
from app.core.hybrid_reasoning.models import HybridReasoningResult, ReasoningMode, TaskExecutionRecord

logger = logging.getLogger("app.core.explainability")


class ExecutionIdGenerator:
    """Generate process-local execution IDs for HRE/EOE traces."""

    _counter = 0

    @classmethod
    def next_id(cls) -> str:
        """Return the next deterministic execution ID for the current process."""
        cls._counter += 1
        return f"HRE-{datetime.now(UTC).year}-{cls._counter:06d}"


class ExplainabilityEngine:
    """Create user-facing and developer-facing execution reports."""

    def next_execution_id(self) -> str:
        """Return a new execution ID."""
        return ExecutionIdGenerator.next_id()

    def event(
        self,
        step_number: int,
        component: str,
        description: str,
        execution_type: ExecutionEventType,
        status: ExecutionEventStatus,
        start_time: str,
        duration_ms: int,
    ) -> ExecutionEvent:
        """Create one timeline event using a start timestamp and measured duration."""
        return ExecutionEvent(
            step_number=step_number,
            component=component,
            description=description,
            execution_type=str(execution_type),
            status=str(status),
            start_time=start_time,
            end_time=utc_now_iso(),
            duration_ms=max(duration_ms, 0),
        )

    def timed_event(
        self,
        events: list[ExecutionEvent],
        component: str,
        description: str,
        execution_type: ExecutionEventType = ExecutionEventType.SYSTEM,
        status: ExecutionEventStatus = ExecutionEventStatus.COMPLETED,
        started_at: float | None = None,
        start_time: str | None = None,
    ) -> None:
        """Append one measured system event to a timeline."""
        started = started_at if started_at is not None else perf_counter()
        events.append(
            self.event(
                step_number=len(events) + 1,
                component=component,
                description=description,
                execution_type=execution_type,
                status=status,
                start_time=start_time or utc_now_iso(),
                duration_ms=round((perf_counter() - started) * 1000),
            )
        )

    def build_report(
        self,
        execution_id: str,
        original_prompt: str,
        optimized_prompts: Sequence[str],
        result: HybridReasoningResult,
        timeline: list[ExecutionEvent],
        total_execution_time_ms: int,
        provider_selected: str,
    ) -> ExplainabilityReport:
        """Build a complete deterministic EOE report from execution metadata."""
        mission_started_at = perf_counter()
        mission_start_time = utc_now_iso()
        token_analytics = self._token_analytics(original_prompt, optimized_prompts, result)
        performance_metrics = self._performance_metrics(result.records, total_execution_time_ms, token_analytics)
        confidence = self._confidence(result)
        trace = self._trace(execution_id, result.records, provider_selected, total_execution_time_ms)
        explanation = self._reasoning_explanation(result)
        self.timed_event(
            events=timeline,
            component="Mission Report Generation",
            description="Generated explainability report from execution metadata.",
            started_at=mission_started_at,
            start_time=mission_start_time,
        )
        report = ExplainabilityReport(
            execution_id=execution_id,
            execution_timeline=timeline,
            reasoning_explanation=explanation,
            performance_metrics=performance_metrics,
            confidence=confidence,
            trace=trace,
            token_analytics=token_analytics,
        )
        logger.info(
            "Mission report generated execution_id=%s reasoning_mode=%s confidence=%s",
            execution_id,
            result.reasoning_mode,
            confidence,
        )
        return report

    def _reasoning_explanation(self, result: HybridReasoningResult) -> str:
        """Return a deterministic explanation of the selected execution strategy."""
        if result.fallback_used:
            return (
                "Orion attempted local deterministic execution first. A local step could not complete safely, "
                "so Orion recovered by routing only the unresolved portion to the configured provider."
            )
        if result.reasoning_mode is ReasoningMode.LOCAL_ONLY:
            return "This request required only deterministic computation, so Orion solved it entirely using its local Computational Reasoning Engine."
        if result.reasoning_mode is ReasoningMode.HYBRID:
            return "This request required both local computation and language generation. Orion solved the deterministic portion locally and delegated only the remaining language task to the configured provider."
        return "This request required language generation or external reasoning, so Orion routed it to the configured provider."

    def _confidence(self, result: HybridReasoningResult) -> int:
        """Return deterministic confidence from execution metadata."""
        if result.fallback_used:
            return 75
        if result.reasoning_mode is ReasoningMode.LOCAL_ONLY:
            if all(record.reasoning_type in {"Arithmetic", "Scientific"} for record in result.records):
                return 100
            return 98
        if result.reasoning_mode is ReasoningMode.HYBRID:
            return 95
        return 85

    def _performance_metrics(
        self,
        records: Sequence[TaskExecutionRecord],
        total_execution_time_ms: int,
        token_analytics: TokenAnalytics,
    ) -> PerformanceMetrics:
        """Aggregate performance metrics from task execution records."""
        local_time = sum(record.processing_time_ms for record in records if not record.used_llm)
        llm_time = sum(record.processing_time_ms for record in records if record.used_llm)
        modules = {record.module for record in records if record.module}
        return PerformanceMetrics(
            total_execution_time_ms=total_execution_time_ms,
            local_computation_time_ms=local_time,
            llm_execution_time_ms=llm_time,
            local_tasks=sum(1 for record in records if not record.used_llm),
            llm_tasks=sum(1 for record in records if record.used_llm),
            fallback_events=sum(1 for record in records if record.fallback_used),
            reasoning_modules_executed=len(modules),
            estimated_tokens_saved=token_analytics.estimated_tokens_saved,
        )

    def _trace(
        self,
        execution_id: str,
        records: Sequence[TaskExecutionRecord],
        provider_selected: str,
        total_execution_time_ms: int,
    ) -> ExecutionTrace:
        """Build a developer-facing trace summary."""
        components = [record.source for record in records]
        modules = sorted({record.module for record in records if record.module})
        errors = [str(record.metadata.get("error")) for record in records if record.metadata.get("error")]
        fallbacks = [str(record.metadata.get("fallback_reason")) for record in records if record.metadata.get("fallback_reason")]
        return ExecutionTrace(
            execution_id=execution_id,
            components_executed=components,
            cre_modules_used=modules,
            provider_selected=provider_selected,
            execution_duration_ms=total_execution_time_ms,
            errors=errors,
            fallbacks=fallbacks,
        )

    def _token_analytics(
        self,
        original_prompt: str,
        optimized_prompts: Sequence[str],
        result: HybridReasoningResult,
    ) -> TokenAnalytics:
        """Estimate token savings using prompt length when provider usage is unavailable."""
        original_prompt_size = self._estimate_tokens(original_prompt)
        optimized_prompt_size = sum(self._estimate_tokens(prompt) for prompt in optimized_prompts)
        baseline = original_prompt_size * max(result.llm_tasks, 1)
        if result.llm_tasks == 0:
            estimated_saved = original_prompt_size
        else:
            estimated_saved = max(baseline - optimized_prompt_size, 0)
        return TokenAnalytics(
            original_prompt_size=original_prompt_size,
            optimized_prompt_size=optimized_prompt_size,
            estimated_tokens_saved=estimated_saved,
            estimated_cost_saved=None,
        )

    def _estimate_tokens(self, text: str) -> int:
        """Estimate token count from character length using a conservative 4 chars/token heuristic."""
        if not text:
            return 0
        return max(1, math.ceil(len(text) / 4))

