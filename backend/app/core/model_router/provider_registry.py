"""Purpose: build provider profiles from runtime provider status."""

from app.core.model_router.capabilities import PROVIDER_MODEL_PROFILES
from app.core.model_router.models import Capability, ModelProfile, ProviderProfile
from app.infrastructure.llm.config_manager import ProviderConfigManager
from app.infrastructure.llm.factory import normalize_provider_name
from app.infrastructure.llm.provider import ProviderConnectionState


class ProviderCapabilityRegistry:
    """Expose provider/model capabilities without knowing provider implementations."""

    def __init__(self, provider_config_manager: ProviderConfigManager) -> None:
        """Create a registry from Orion's runtime provider manager."""
        self._provider_config_manager = provider_config_manager

    def profiles(self) -> list[ProviderProfile]:
        """Return provider profiles decorated with current runtime status."""
        profiles: list[ProviderProfile] = []
        for status in self._provider_config_manager.list_statuses():
            provider_id = normalize_provider_name(status.provider)
            profiles.append(
                ProviderProfile(
                    id=provider_id,
                    display_name=status.provider,
                    configured=status.configured,
                    connected=status.connected,
                    status=status.status,
                    models=self._models_for(provider_id, status.model),
                    priority=80 if provider_id == self._provider_config_manager.get_active_provider() else 60,
                )
            )
        return profiles

    def active_provider_id(self) -> str:
        """Return Orion's active manual provider id."""
        return self._provider_config_manager.get_active_provider()

    def active_mode(self) -> str:
        """Return the active provider execution mode."""
        return self._provider_config_manager.get_execution_mode()

    def capable_profiles(self, capabilities: list[Capability]) -> list[tuple[ProviderProfile, ModelProfile]]:
        """Return configured providers whose models support all required capabilities."""
        required = set(capabilities)
        candidates: list[tuple[ProviderProfile, ModelProfile]] = []
        for profile in self.profiles():
            if not profile.configured or profile.id in {"ollama", "huggingface"}:
                continue
            for model in profile.models:
                if required.issubset(model.capabilities):
                    candidates.append((profile, model))
        return candidates

    def _models_for(self, provider_id: str, configured_model: str) -> list[ModelProfile]:
        """Return model profiles, preserving the user's configured model when possible."""
        if provider_id in {"ollama", "huggingface"} and configured_model:
            return [ModelProfile(configured_model, configured_model, {Capability.TEXT_GENERATION}, 40, 40, 100)]
        known_models = PROVIDER_MODEL_PROFILES.get(provider_id, [])
        for model in known_models:
            if model.id == configured_model:
                return [model, *[candidate for candidate in known_models if candidate.id != configured_model]]
        if known_models:
            template = known_models[0]
            configured_profile = ModelProfile(
                id=configured_model,
                display_name=configured_model,
                capabilities=set(template.capabilities),
                quality_score=template.quality_score,
                latency_score=template.latency_score,
                cost_score=template.cost_score,
                context_score=template.context_score,
                priority=template.priority,
            )
            return [configured_profile, *known_models]
        return []

    def provider_available_for_execution(self, profile: ProviderProfile) -> bool:
        """Return whether a provider may be attempted for execution."""
        return profile.configured and profile.status != ProviderConnectionState.AUTH_ERROR.value
