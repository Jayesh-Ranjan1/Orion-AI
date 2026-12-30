"""Purpose: select local/provider execution paths from task capabilities."""

from time import perf_counter

from app.core.hybrid_reasoning.models import DecomposedTask, TaskExecutionType
from app.core.model_router.models import (
    Capability,
    ProviderExecutionMode,
    ProviderProfile,
    RoutingDecision,
    RoutingStage,
    TaskType,
)
from app.core.model_router.policy import RoutingPolicy
from app.core.model_router.provider_registry import ProviderCapabilityRegistry
from app.core.model_router.scoring import ProviderScorer
from app.core.model_router.task_classifier import TaskClassifier
from app.core.model_router.local_registry import LocalPolicy, local_category
from app.core.errors import LLMProviderDiagnosticError


class SmartModelRouter:
    """Deterministic capability-based router for local-first AI orchestration."""

    def __init__(
        self,
        provider_registry: ProviderCapabilityRegistry,
        classifier: TaskClassifier | None = None,
        scorer: ProviderScorer | None = None,
        policy: RoutingPolicy | None = None,
    ) -> None:
        """Create a router with injectable policy, classifier, and scorer."""
        self._provider_registry = provider_registry
        self._classifier = classifier or TaskClassifier()
        self._scorer = scorer or ProviderScorer()
        self._policy = policy or RoutingPolicy()

    async def local_auto_route(self, task: DecomposedTask, policy: LocalPolicy, inventory, visitor: bool,
                               select=None) -> RoutingDecision:
        """Classify the HRE task and consult the authorized local catalog only for generation."""
        kind = self._classifier.classify(task)
        required = self._classifier.required_capabilities(kind)
        if task.execution_type is TaskExecutionType.LOCAL:
            return self._local_decision(ProviderExecutionMode.AUTOMATIC, kind, required, task.operation)
        category = local_category(kind, task.prompt)
        started = perf_counter()
        digest = None
        try:
            if select is not None:
                model, reason, fallback, digest = await select(category)
            else:
                models = await inventory()
                model, reason, fallback = policy.select(category, models, visitor)
                digest = models.get(model, {}).get("digest")
        except LLMProviderDiagnosticError as exc:
            model, reason, fallback = "", exc.failure.value, False
        return RoutingDecision(
            mode=ProviderExecutionMode.AUTOMATIC, task_type=kind, required_capabilities=required,
            selected_provider="ollama" if model else None, selected_model=model or None,
            execution_stage="provider_execution" if model else "no_local_model", reason=reason,
            fallback_provider=None, score=0, confidence=0, local_execution_possible=False,
            requires_llm=bool(model), metadata={"category": category, "local_fallback": fallback,
                                               "digest": digest, "routing_ms": round((perf_counter() - started) * 1000, 3)},
        )

    def route(self, task: DecomposedTask, mode: str | ProviderExecutionMode | None = None) -> RoutingDecision:
        """Return a routing decision for one decomposed task."""
        execution_mode = self._policy.normalize_mode(mode or self._provider_registry.active_mode())
        task_type = self._classifier.classify(task)
        required = self._classifier.required_capabilities(task_type)
        complexity = self._classifier.complexity(task)

        if task.execution_type is TaskExecutionType.LOCAL:
            return self._local_decision(execution_mode, task_type, required, task.operation)

        if execution_mode is ProviderExecutionMode.LOCAL_ONLY:
            return self._blocked_local_only_decision(task_type, required)

        if execution_mode is ProviderExecutionMode.MANUAL:
            return self._manual_decision(task_type, required, complexity)

        return self._automatic_decision(task_type, required, complexity)

    def route_many(self, tasks: list[DecomposedTask], mode: str | ProviderExecutionMode | None = None) -> list[RoutingDecision]:
        """Return routing decisions for multiple execution stages."""
        return [self.route(task, mode) for task in tasks]

    def _local_decision(
        self,
        mode: ProviderExecutionMode,
        task_type: TaskType,
        required: list[Capability],
        operation: str,
    ) -> RoutingDecision:
        """Return a local deterministic routing decision."""
        stage = RoutingStage(
            name=operation,
            required_capabilities=[str(capability) for capability in required],
            selected_provider="Local",
            selected_model="CRE",
            reason="Deterministic task can execute through Orion's local reasoning engine.",
        )
        return RoutingDecision(
            mode=mode,
            task_type=task_type,
            required_capabilities=required,
            selected_provider="Local",
            selected_model="CRE",
            execution_stage=operation,
            reason="Local deterministic execution selected before any provider.",
            fallback_provider=None,
            score=100,
            confidence=100,
            local_execution_possible=True,
            requires_llm=False,
            stages=[stage],
        )

    def _blocked_local_only_decision(self, task_type: TaskType, required: list[Capability]) -> RoutingDecision:
        """Return a decision that blocks provider execution in Local Only mode."""
        return RoutingDecision(
            mode=ProviderExecutionMode.LOCAL_ONLY,
            task_type=task_type,
            required_capabilities=required,
            selected_provider=None,
            selected_model=None,
            execution_stage="provider_blocked",
            reason="Local Only mode is enabled and no local deterministic handler supports this task.",
            fallback_provider=None,
            score=0,
            confidence=100,
            local_execution_possible=False,
            requires_llm=False,
        )

    def _manual_decision(self, task_type: TaskType, required: list[Capability], complexity: int) -> RoutingDecision:
        """Return a decision for the user-selected manual provider when capable."""
        active_provider = self._provider_registry.active_provider_id()
        if active_provider in {"ollama", "huggingface"}:
            profile = next(profile for profile in self._provider_registry.profiles() if profile.id == active_provider)
            return self._provider_decision(
                ProviderExecutionMode.MANUAL, task_type, required, profile,
                  profile.models[0].id if profile.models else "", 100,
                  "Manual mode pins this request to the selected provider without fallback.", [],
            )
        candidates = self._provider_registry.capable_profiles(required)
        active_candidates = [(profile, model) for profile, model in candidates if profile.id == active_provider]
        if active_candidates:
            profile, model = active_candidates[0]
            score = self._scorer.score(profile, model, required, task_type, complexity, preferred_provider=active_provider)
            return self._provider_decision(
                ProviderExecutionMode.MANUAL,
                task_type,
                required,
                profile,
                model.id,
                score,
                "Manual mode selected the active provider because it matches the required capabilities.",
                candidates,
            )
        return self._automatic_decision(
            task_type,
            required,
            complexity,
            manual_fallback_reason="Manual provider lacks the required capability; compatible fallback selected.",
        )

    def _automatic_decision(
        self,
        task_type: TaskType,
        required: list[Capability],
        complexity: int,
        manual_fallback_reason: str | None = None,
    ) -> RoutingDecision:
        """Return the highest-scoring compatible provider decision."""
        candidates = self._provider_registry.capable_profiles(required)
        if not candidates:
            return RoutingDecision(
                mode=ProviderExecutionMode.AUTOMATIC,
                task_type=task_type,
                required_capabilities=required,
                selected_provider=None,
                selected_model=None,
                execution_stage="no_capable_provider",
                reason="No configured provider advertises every required capability for this task.",
                fallback_provider=None,
                score=0,
                confidence=30,
                local_execution_possible=False,
                requires_llm=True,
            )

        scored = sorted(
            (
                (self._scorer.score(profile, model, required, task_type, complexity), profile, model.id)
                for profile, model in candidates
            ),
            key=lambda item: item[0],
            reverse=True,
        )
        score, profile, model_id = scored[0]
        reason = manual_fallback_reason or "Automatic mode selected the best capability, availability, latency, and cost fit."
        return self._provider_decision(
            ProviderExecutionMode.AUTOMATIC,
            task_type,
            required,
            profile,
            model_id,
            score,
            reason,
            candidates,
        )

    def _provider_decision(
        self,
        mode: ProviderExecutionMode,
        task_type: TaskType,
        required: list[Capability],
        profile: ProviderProfile,
        model_id: str,
        score: int,
        reason: str,
        candidates: list[tuple[ProviderProfile, object]],
    ) -> RoutingDecision:
        """Build a provider-backed routing decision."""
        fallback_provider = next((candidate.id for candidate, _model in candidates if candidate.id != profile.id), None)
        stages = self._stages_for(task_type, required, profile.id, model_id, reason)
        return RoutingDecision(
            mode=mode,
            task_type=task_type,
            required_capabilities=required,
            selected_provider=profile.id,
            selected_model=model_id,
            execution_stage="provider_execution",
            reason=reason,
            fallback_provider=fallback_provider,
            score=score,
            confidence=max(50, min(score, 98)),
            local_execution_possible=False,
            requires_llm=True,
            stages=stages,
            metadata={"provider_status": profile.status, "provider_configured": profile.configured},
        )

    def _stages_for(
        self,
        task_type: TaskType,
        required: list[Capability],
        provider_id: str,
        model_id: str,
        reason: str,
    ) -> list[RoutingStage]:
        """Return observable execution stages for the Mission Report."""
        capabilities = [str(capability) for capability in required]
        if task_type is TaskType.IMAGE_GENERATION:
            return [
                RoutingStage("prompt_planning", [str(Capability.TEXT_GENERATION)], provider_id, model_id, "Plan the image prompt if a text model is available."),
                RoutingStage("image_generation", capabilities, provider_id, model_id, reason),
            ]
        if task_type in {TaskType.DOCUMENT_ANALYSIS, TaskType.RESEARCH, TaskType.STRUCTURED_GENERATION}:
            return [
                RoutingStage("analysis", capabilities, provider_id, model_id, reason),
                RoutingStage("structured_response", [str(Capability.STRUCTURED_OUTPUT)], provider_id, model_id, "Prepare a structured response when supported."),
            ]
        return [RoutingStage("provider_execution", capabilities, provider_id, model_id, reason)]
