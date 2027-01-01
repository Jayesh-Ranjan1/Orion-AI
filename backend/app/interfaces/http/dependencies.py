"""Purpose: build HTTP endpoint dependencies from application services."""

import hmac
import json
import secrets
from time import perf_counter

from app.application.ports.cache import CacheProvider
from app.application.services.chat_service import ChatService
from app.core.config import Settings, get_settings
from app.core.hybrid_reasoning import HybridReasoningEngine
from app.core.model_router.provider_registry import ProviderCapabilityRegistry
from app.core.model_router.router import SmartModelRouter
from app.core.hybrid_reasoning.models import DecomposedTask, TaskExecutionType
from app.core.model_router.task_classifier import TaskClassifier
from app.decision_engine.decision_engine import DecisionEngine
from app.decision_engine.handlers.computational_reasoning_handler import ComputationalReasoningHandler
from app.decision_engine.handlers.greeting_handler import GreetingHandler
from app.decision_engine.handlers.llm_handler import LLMHandler
from app.decision_engine.handlers.local_knowledge_handler import LocalKnowledgeHandler
from app.decision_engine.intent_detector import Intent, IntentDetector
from app.infrastructure.llm.config_manager import ProviderConfigManager
from app.infrastructure.llm.factory import create_llm_provider_from_config
from app.infrastructure.llm.provider import ProviderStatus
from app.infrastructure.llm.providers.ollama_provider import DEFAULT_OLLAMA_URL
from app.core.model_router.local_registry import LocalPolicy
from app.decision_engine.handlers.local_auto_handler import LocalAutoHandler
from fastapi import Request
from app.core.context_optimization import wants_assistant
from app.interfaces.http.schemas import ChatRequest

_provider_config_manager: ProviderConfigManager | None = None
_provider_config_signature: tuple[object, ...] | None = None
_cache_scope_secret = secrets.token_bytes(32)


def _provider_manager_signature(settings: Settings) -> tuple[object, ...]:
    """Return settings values that determine initial runtime provider state."""
    return (
        settings.llm_provider,
        settings.provider_execution_mode,
        settings.gemini_api_key,
        settings.gemini_model,
        settings.ollama_model,
        settings.groq_api_key,
        settings.groq_model,
        settings.groq_base_url,
        settings.runtime_provider_config_path,
    )


def get_provider_config_manager() -> ProviderConfigManager:
    """Return the runtime provider configuration manager singleton."""
    global _provider_config_manager, _provider_config_signature

    settings = get_settings()
    signature = _provider_manager_signature(settings)
    if _provider_config_manager is None or _provider_config_signature != signature:
        _provider_config_manager = ProviderConfigManager(settings=settings)
        _provider_config_signature = signature

    return _provider_config_manager


def reset_provider_config_manager_for_tests() -> None:
    """Reset runtime provider manager singleton for isolated tests."""
    global _provider_config_manager, _provider_config_signature
    _provider_config_manager = None
    _provider_config_signature = None


def get_chat_service(provider: str | None = None) -> ChatService:
    """Return a chat service configured with the selected runtime LLM provider."""
    llm_provider = get_provider_config_manager().create_provider(provider)

    return ChatService(llm_provider=llm_provider)


def get_cache_provider(request: Request) -> CacheProvider:
    """Return the response-cache partition for the authenticated conversation."""
    owner, admin = request.state.identity
    return request.app.state.session_caches.get(owner, bool(admin))


def get_current_provider_status() -> ProviderStatus:
    """Return status for the active runtime provider."""
    return get_provider_config_manager().get_status()


def get_current_provider_name(provider: str | None = None) -> str:
    """Return provider display name without creating a provider client."""
    return get_provider_config_manager().get_status(provider).provider


def mark_provider_online(provider: str | None, latency_ms: int) -> None:
    """Record a real successful provider call for status reporting."""
    get_provider_config_manager().mark_provider_online(provider, latency_ms)


def mark_provider_failure(provider: str | None, error: Exception) -> None:
    """Record a real provider failure for status reporting."""
    get_provider_config_manager().mark_provider_failure(provider, error)


def get_smart_model_router() -> SmartModelRouter:
    """Return the Smart Model Router backed by runtime provider capabilities."""
    registry = ProviderCapabilityRegistry(get_provider_config_manager())
    return SmartModelRouter(provider_registry=registry)


def get_decision_engine(http: Request, request: ChatRequest) -> DecisionEngine:
    """Return a Decision Engine configured with HRE and local-first handlers."""
    visitor = not http.state.identity[1]
    manager = get_provider_config_manager()
    router = get_smart_model_router()

    def memory(owner, prompt):
        return http.app.state.sessions.retrieve_memory(owner, prompt)

    def history(owner, prompt):
        return http.app.state.sessions.conversation.context_candidates(
            owner, request.conversation_id, include_assistant=wants_assistant(prompt),
        )
    if visitor or manager.get_execution_mode() == "AUTOMATIC":
        config = manager.get_provider_config("ollama")
        policy = LocalPolicy.read(manager.local_policy_path, http.app.state.settings.visitor_model or config.model)
        llm_handler = LocalAutoHandler(router, policy, config.base_url or DEFAULT_OLLAMA_URL, visitor,
                                      http.state.identity[0], get_cache_provider(http),
                                      http.app.state.local_model_index, memory=memory,
                                      conversation_id=request.conversation_id,
                                      history=history, original_question=request.message)
        http.state.local_executions = llm_handler.executions
    else:
        http.state.manual_executions = []
        llm_handler = _admin_llm_handler(http.state.identity[0], get_cache_provider(http),
                                         http.state.manual_executions, request.conversation_id)
    search = http.app.state.web_search if isinstance(llm_handler, LocalAutoHandler) else None
    return _assemble_engine(
        llm_handler, router, search=search, scope=http.state.identity[0] + ":" + request.conversation_id,
        automatic_web=not search or not http.app.state.sessions.memory_settings(http.state.identity[0])["enabled"],
    )


def _admin_llm_handler(session_id: str, cache: CacheProvider, executions: list | None = None,
                       conversation_id: str = "default") -> LLMHandler:
    snapshot = None
    adapter = None

    def cache_scope(provider: str | None) -> str:
        config = snapshot or get_provider_config_manager().get_provider_config(provider)
        fields = ["admin", session_id, conversation_id, config.provider, config.model, config.base_url, config.api_key]
        return hmac.digest(_cache_scope_secret, json.dumps(fields).encode(), "sha256").hex()

    def service(provider=None):
        nonlocal adapter
        if snapshot is None:
            return get_chat_service(provider)
        adapter = create_llm_provider_from_config(snapshot.to_llm_config())
        return ChatService(adapter)

    class ReportingHandler(LLMHandler):
        async def handle(self, message: str, provider: str | None = None) -> str:
            nonlocal snapshot, adapter
            manager = get_provider_config_manager()
            config = manager.get_provider_config(provider)
            snapshot = config if executions is not None else None
            adapter = None
            mode = manager.get_execution_mode()
            start = perf_counter()
            answer = await super().handle(message, config.provider)
            if executions is not None:
                category = TaskClassifier().classify(DecomposedTask(message, "generation", TaskExecutionType.LLM))
                executions.append(dict(model=config.model, provider=config.provider, mode=mode,
                    category=category.value, reason="Configured provider execution.",
                    location="Local" if config.provider == "ollama" else "External",
                    status="Generated" if self.last_used_llm else "Cached", fallback=False,
                    cache_status=self.last_cache_status, cache_lookup_ms=self.last_cache_lookup_time_ms,
                    latency_ms=round((perf_counter() - start) * 1000),
                    **({"inference_ms": self.last_provider_time_ms} if self.last_used_llm else {}),
                    usage=getattr(adapter, "usage", {}).copy()))
            return answer

    return ReportingHandler(
        chat_service_factory=service,
        provider_name_factory=get_current_provider_name,
        cache_provider=cache,
        provider_success_callback=mark_provider_online,
        provider_failure_callback=mark_provider_failure,
        cache_scope=cache_scope,
    )


def _assemble_engine(llm_handler: LLMHandler, router: SmartModelRouter | None, search=None, scope="",
                     automatic_web=True) -> DecisionEngine:
    return DecisionEngine(
        intent_detector=IntentDetector(),
        web_search=search,
        web_scope=scope,
        automatic_web=automatic_web,
        handlers={
            Intent.GREETING: GreetingHandler(),
            Intent.CALCULATOR: ComputationalReasoningHandler(),
            Intent.LOCAL_KNOWLEDGE: LocalKnowledgeHandler(),
            Intent.GENERAL: llm_handler,
        },
        hybrid_reasoning_engine=HybridReasoningEngine(
            llm_executor=llm_handler.handle,
            model_router=router,
            local_auto=llm_handler if isinstance(llm_handler, LocalAutoHandler) else None,
        ),
    )
