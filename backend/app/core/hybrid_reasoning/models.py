"""Purpose: define structured contracts for the Hybrid Reasoning Engine."""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Any
from uuid import uuid4

if TYPE_CHECKING:
    from app.core.explainability.models import ExplainabilityReport


class TaskExecutionType(StrEnum):
    """Execution path selected for a decomposed task."""

    LOCAL = "LOCAL"
    LLM = "LLM"


class DifficultyCategory(StrEnum):
    """Difficulty classification for a decomposed task."""

    LOCAL_ONLY = "LOCAL_ONLY"
    HYBRID = "HYBRID"
    LLM_ONLY = "LLM_ONLY"


class ReasoningMode(StrEnum):
    """Overall orchestration mode for a request."""

    LOCAL_ONLY = "LOCAL_ONLY"
    HYBRID = "HYBRID"
    LLM_ONLY = "LLM_ONLY"


@dataclass(frozen=True)
class DecomposedTask:
    """One executable unit produced from a user prompt."""

    prompt: str
    operation: str
    execution_type: TaskExecutionType
    id: str = field(default_factory=lambda: str(uuid4()))
    depends_on: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class TaskExecutionRecord:
    """Execution output and metadata for one decomposed task."""

    task: DecomposedTask
    output: str
    success: bool
    source: str
    used_llm: bool
    fallback_used: bool = False
    module: str | None = None
    operation: str | None = None
    reasoning_type: str | None = None
    local_library_used: str | None = None
    processing_time_ms: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)
    routing_decision: dict[str, Any] | None = None


@dataclass(frozen=True)
class HybridReasoningResult:
    """Final result returned by the Hybrid Reasoning Engine."""

    handled: bool
    response: str
    reasoning_mode: ReasoningMode
    records: list[TaskExecutionRecord]
    fallback_used: bool = False
    tokens_saved: bool = False
    explainability_report: "ExplainabilityReport | None" = None

    @property
    def total_tasks(self) -> int:
        """Return the total number of executed tasks."""
        return len(self.records)

    @property
    def local_tasks(self) -> int:
        """Return the number of tasks completed without an LLM."""
        return sum(1 for record in self.records if not record.used_llm)

    @property
    def llm_tasks(self) -> int:
        """Return the number of tasks completed through an LLM."""
        return sum(1 for record in self.records if record.used_llm)

    @property
    def execution_order(self) -> list[str]:
        """Return task operation names in execution order."""
        return [record.task.operation for record in self.records]

    @property
    def routing_decisions(self) -> list[dict[str, Any]]:
        """Return safe router decisions recorded during execution."""
        return [record.routing_decision for record in self.records if record.routing_decision]
