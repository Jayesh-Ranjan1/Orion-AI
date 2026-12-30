"""Purpose: define Smart Model Router exceptions."""

from app.core.errors import ApplicationError


class ModelRouterError(ApplicationError):
    """Base class for expected model router failures."""


class NoCapableProvider(ModelRouterError):
    """Raised when no configured provider can satisfy required capabilities."""


class ProviderModeError(ModelRouterError):
    """Raised when provider execution mode is invalid or unsupported."""
