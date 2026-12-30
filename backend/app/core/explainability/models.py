"""Purpose: define structured explainability and observability contracts."""

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any


class ExecutionEventType(StrEnum):
    """Execution channel for one timeline event."""

    LOCAL = "LOCAL"
    LLM = "LLM"
    SYSTEM = "SYSTEM"


class ExecutionEventStatus(StrEnum):
    """Completion state for one timeline event."""

    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    RECOVERED = "RECOVERED"


@dataclass(frozen=True)
class ExecutionEvent:
    """Chronological execution event displayed in Mission Report."""

    step_number: int
    component: str
    description: str
    execution_type: str
    status: str
    start_time: str
    end_time: str
    duration_ms: int

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe event representation."""
        return asdict(self)


@dataclass(frozen=True)
class PerformanceMetrics:
    """Aggregated execution metrics for one Orion request."""

    total_execution_time_ms: int
    local_computation_time_ms: int
    llm_execution_time_ms: int
    local_tasks: int
    llm_tasks: int
    fallback_events: int
    reasoning_modules_executed: int
    estimated_tokens_saved: int

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe metrics representation."""
        return asdict(self)


@dataclass(frozen=True)
class TokenAnalytics:
    """Estimated prompt optimization analytics."""

    original_prompt_size: int
    optimized_prompt_size: int
    estimated_tokens_saved: int
    estimated_cost_saved: float | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe token analytics representation."""
        return asdict(self)


@dataclass(frozen=True)
class ExecutionTrace:
    """Developer-facing trace summary for observability and debugging."""

    execution_id: str
    components_executed: list[str]
    cre_modules_used: list[str]
    provider_selected: str
    execution_duration_ms: int
    errors: list[str] = field(default_factory=list)
    fallbacks: list[str] = field(default_factory=list)
    routing_decisions: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe trace representation."""
        return asdict(self)


@dataclass(frozen=True)
class ExplainabilityReport:
    """Complete EOE report attached to Orion Insight."""

    execution_id: str
    execution_timeline: list[ExecutionEvent]
    reasoning_explanation: str
    performance_metrics: PerformanceMetrics
    confidence: int
    trace: ExecutionTrace
    token_analytics: TokenAnalytics

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe report representation."""
        return {
            "execution_id": self.execution_id,
            "execution_timeline": [event.to_dict() for event in self.execution_timeline],
            "reasoning_explanation": self.reasoning_explanation,
            "performance_metrics": self.performance_metrics.to_dict(),
            "confidence": self.confidence,
            "trace": self.trace.to_dict(),
            "token_analytics": self.token_analytics.to_dict(),
        }


def utc_now_iso() -> str:
    """Return a compact UTC timestamp for timeline events."""
    return datetime.now(UTC).isoformat()

