"""Purpose: create structured fallback requests for unsupported local reasoning."""

from dataclasses import dataclass, field
from typing import Any

from app.core.reasoning.result import ReasoningResult
from app.core.reasoning.task import ReasoningTask


@dataclass(frozen=True)
class FallbackRequest:
    """Structured fallback object returned before any LLM decision is made."""

    requires_llm: bool
    remaining_problem: str
    unsupported_reason: str
    suggested_module: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class FallbackBuilder:
    """Build fallback results without invoking providers."""

    def build(self, task: ReasoningTask, reason: str, suggested_module: str | None = None, processing_time_ms: int = 0) -> ReasoningResult:
        """Return a ReasoningResult that asks an outer layer to decide on LLM use."""
        fallback = FallbackRequest(
            requires_llm=True,
            remaining_problem=task.original_prompt,
            unsupported_reason=reason,
            suggested_module=suggested_module,
            metadata={"task_id": task.id, "intent": task.intent},
        )
        return ReasoningResult(
            success=False,
            module=suggested_module,
            answer=None,
            confidence=0.0,
            processing_time_ms=processing_time_ms,
            requires_llm=fallback.requires_llm,
            unsupported_reason=fallback.unsupported_reason,
            remaining_problem=fallback.remaining_problem,
            metadata={"fallback": fallback, "task_id": task.id, "intent": task.intent},
        )