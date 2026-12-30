"""Purpose: define reusable reasoning result models."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ReasoningResult:
    """Structured output returned by all CRE executions."""

    success: bool
    module: str | None
    answer: str | None
    steps: list[str] = field(default_factory=list)
    confidence: float = 0.0
    processing_time_ms: int = 0
    requires_llm: bool = False
    unsupported_reason: str | None = None
    remaining_problem: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)