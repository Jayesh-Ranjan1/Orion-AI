"""Purpose: define Computational Reasoning Engine exceptions."""


class ReasoningModuleError(Exception):
    """Base exception for reasoning module failures."""


class UnsupportedOperation(ReasoningModuleError):
    """Raised when a module cannot execute a requested operation."""


class ParsingError(ReasoningModuleError):
    """Raised when a prompt cannot be parsed into a reasoning task."""


class NormalizationError(ReasoningModuleError):
    """Raised when prompt normalization fails."""


class ReasoningTimeout(ReasoningModuleError):
    """Raised when local reasoning exceeds an allowed time budget."""


class UnknownIntent(ReasoningModuleError):
    """Raised when a deterministic intent cannot be classified."""