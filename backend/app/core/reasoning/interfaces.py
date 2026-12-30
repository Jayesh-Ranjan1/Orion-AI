"""Purpose: define abstract interfaces for CRE modules."""

from abc import ABC, abstractmethod
from typing import Any

from app.core.reasoning.result import ReasoningResult
from app.core.reasoning.task import ReasoningTask


class ReasoningModule(ABC):
    """Abstract base class that every pluggable reasoning module implements."""

    @abstractmethod
    def name(self) -> str:
        """Return the stable module name used by the registry and logs."""
        raise NotImplementedError

    @abstractmethod
    def supported_operations(self) -> set[str]:
        """Return operation identifiers supported by this module."""
        raise NotImplementedError

    @abstractmethod
    def can_handle(self, task: ReasoningTask) -> bool:
        """Return whether this module can execute the supplied task locally."""
        raise NotImplementedError

    @abstractmethod
    def execute(self, task: ReasoningTask) -> ReasoningResult:
        """Execute local reasoning and return a structured result."""
        raise NotImplementedError

    @abstractmethod
    def health(self) -> dict[str, Any]:
        """Return lightweight operational health metadata."""
        raise NotImplementedError

    @abstractmethod
    def metadata(self) -> dict[str, Any]:
        """Return descriptive module metadata for tooling and dashboards."""
        raise NotImplementedError
