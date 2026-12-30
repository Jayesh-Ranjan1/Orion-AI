"""Purpose: define Orion's internal reasoning task model."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4


@dataclass(frozen=True)
class ReasoningTask:
    """Reusable task object used as the CRE internal language."""

    original_prompt: str
    normalized_prompt: str
    intent: str
    id: str = field(default_factory=lambda: str(uuid4()))
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
    entities: dict[str, Any] = field(default_factory=dict)
    operation: str | None = None
    parameters: dict[str, Any] = field(default_factory=dict)
    priority: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)