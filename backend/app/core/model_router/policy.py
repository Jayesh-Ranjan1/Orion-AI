"""Purpose: enforce provider execution mode policy for model routing."""

from app.core.model_router.models import ProviderExecutionMode


class RoutingPolicy:
    """Normalize and apply high-level execution mode policy."""

    def normalize_mode(self, mode: str | ProviderExecutionMode | None) -> ProviderExecutionMode:
        """Return a supported execution mode, defaulting to manual for compatibility."""
        if isinstance(mode, ProviderExecutionMode):
            return mode
        try:
            return ProviderExecutionMode(str(mode or ProviderExecutionMode.MANUAL).upper())
        except ValueError:
            return ProviderExecutionMode.MANUAL
