"""Purpose: define Smart Model Router data contracts and enums."""

from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any


class ProviderExecutionMode(StrEnum):
    """User/provider execution policy for LLM-capable work."""

    AUTOMATIC = "AUTOMATIC"
    MANUAL = "MANUAL"
    LOCAL_ONLY = "LOCAL_ONLY"


class TaskType(StrEnum):
    """Extensible task categories recognized by the Smart Model Router."""

    ARITHMETIC = "arithmetic"
    SCIENTIFIC_CALCULATION = "scientific_calculation"
    ALGEBRA = "algebra"
    LINEAR_ALGEBRA = "linear_algebra"
    GENERAL_KNOWLEDGE = "general_knowledge"
    REASONING = "reasoning"
    CODING = "coding"
    DEBUGGING = "debugging"
    CREATIVE_WRITING = "creative_writing"
    SUMMARIZATION = "summarization"
    DOCUMENT_ANALYSIS = "document_analysis"
    IMAGE_GENERATION = "image_generation"
    IMAGE_UNDERSTANDING = "image_understanding"
    RESEARCH = "research"
    DATA_ANALYSIS = "data_analysis"
    STRUCTURED_GENERATION = "structured_generation"
    TOOL_EXECUTION = "tool_execution"
    UNKNOWN = "unknown"


class Capability(StrEnum):
    """Provider/model capabilities used for routing decisions."""

    TEXT_GENERATION = "text_generation"
    REASONING = "reasoning"
    CODE_GENERATION = "code_generation"
    STRUCTURED_OUTPUT = "structured_output"
    SUMMARIZATION = "summarization"
    LONG_CONTEXT = "long_context"
    VISION = "vision"
    IMAGE_GENERATION = "image_generation"
    TOOL_CALLING = "tool_calling"
    LOW_LATENCY = "low_latency"
    CURRENT_INFORMATION = "current_information"
    LOCAL_DETERMINISTIC = "local_deterministic"


@dataclass(frozen=True)
class ModelProfile:
    """Capability and preference metadata for one model."""

    id: str
    display_name: str
    capabilities: set[Capability]
    quality_score: int
    latency_score: int
    cost_score: int
    context_score: int = 50
    priority: int = 50


@dataclass(frozen=True)
class ProviderProfile:
    """Capability metadata for one provider and its models."""

    id: str
    display_name: str
    configured: bool
    connected: bool
    status: str
    models: list[ModelProfile]
    priority: int = 50


@dataclass(frozen=True)
class RoutingStage:
    """One planned execution stage for a routed task."""

    name: str
    required_capabilities: list[str]
    selected_provider: str | None
    selected_model: str | None
    reason: str

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe stage representation."""
        return asdict(self)


@dataclass(frozen=True)
class RoutingDecision:
    """Safe, structured decision emitted by the Smart Model Router."""

    mode: ProviderExecutionMode
    task_type: TaskType
    required_capabilities: list[Capability]
    selected_provider: str | None
    selected_model: str | None
    execution_stage: str
    reason: str
    fallback_provider: str | None
    score: int
    confidence: int
    local_execution_possible: bool
    requires_llm: bool
    stages: list[RoutingStage] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def can_execute(self) -> bool:
        """Return whether the selected path can execute now."""
        return self.local_execution_possible or bool(self.selected_provider)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe routing decision."""
        return {
            "mode": str(self.mode),
            "task_type": str(self.task_type),
            "required_capabilities": [str(capability) for capability in self.required_capabilities],
            "selected_provider": self.selected_provider,
            "selected_model": self.selected_model,
            "execution_stage": self.execution_stage,
            "reason": self.reason,
            "fallback_provider": self.fallback_provider,
            "score": self.score,
            "confidence": self.confidence,
            "local_execution_possible": self.local_execution_possible,
            "requires_llm": self.requires_llm,
            "stages": [stage.to_dict() for stage in self.stages],
            "metadata": self.metadata,
        }
