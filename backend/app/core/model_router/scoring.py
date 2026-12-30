"""Purpose: score provider/model candidates for deterministic routing."""

from app.core.model_router.models import Capability, ModelProfile, ProviderProfile, TaskType
from app.infrastructure.llm.provider import ProviderConnectionState


class ProviderScorer:
    """Score provider candidates from capability fit, status, and task needs."""

    def score(
        self,
        profile: ProviderProfile,
        model: ModelProfile,
        required_capabilities: list[Capability],
        task_type: TaskType,
        complexity: int,
        preferred_provider: str | None = None,
    ) -> int:
        """Return a deterministic routing score from 0 to 100."""
        required = set(required_capabilities)
        capability_score = round(len(required.intersection(model.capabilities)) / max(len(required), 1) * 35)
        availability_score = self._availability_score(profile)
        fit_score = self._task_fit_score(model, task_type, complexity)
        preference_score = 8 if preferred_provider and profile.id == preferred_provider else 0
        raw_score = capability_score + availability_score + fit_score + preference_score
        return min(raw_score, 100)

    def _availability_score(self, profile: ProviderProfile) -> int:
        """Score provider availability without faking online status."""
        if profile.status == ProviderConnectionState.ONLINE.value:
            return 25
        if profile.configured and profile.status == ProviderConnectionState.OFFLINE.value:
            return 14
        if profile.configured:
            return 8
        return 0

    def _task_fit_score(self, model: ModelProfile, task_type: TaskType, complexity: int) -> int:
        """Score model quality/cost/latency fit for a task."""
        if task_type in {TaskType.CODING, TaskType.DEBUGGING, TaskType.REASONING}:
            return round((model.quality_score * 0.45 + model.context_score * 0.25 + model.latency_score * 0.15 + model.cost_score * 0.15) / 4)
        if task_type in {TaskType.SUMMARIZATION, TaskType.DOCUMENT_ANALYSIS}:
            return round((model.context_score * 0.45 + model.quality_score * 0.3 + model.cost_score * 0.15 + model.latency_score * 0.1) / 4)
        if complexity < 35:
            return round((model.latency_score * 0.45 + model.cost_score * 0.35 + model.quality_score * 0.2) / 4)
        return round((model.quality_score * 0.45 + model.latency_score * 0.25 + model.cost_score * 0.2 + model.context_score * 0.1) / 4)
