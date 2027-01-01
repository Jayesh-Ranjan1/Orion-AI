"""Purpose: attach HTTP endpoints directly to the FastAPI app."""

from fastapi import Depends, FastAPI, HTTPException, Request
from time import perf_counter
from uuid import uuid4
from app.decision_engine.intent_detector import Intent, IntentDetector

from app.application.ports.cache import CacheProvider
from app.core.config import Settings, get_settings
from app.core.errors import LLMConfigurationError, LLMProviderDiagnosticError
from app.core.model_router.models import Capability, TaskType
from app.core.model_router.local_registry import LocalPolicy
from app.infrastructure.llm.providers.ollama_provider import DEFAULT_OLLAMA_URL, OllamaProvider
from app.decision_engine.decision_engine import DecisionEngine
from app.infrastructure.llm.config_manager import ProviderConfigManager, ProviderOperationResult
from app.infrastructure.llm.provider import ProviderStatus
from app.interfaces.http.dependencies import get_cache_provider, get_current_provider_status, get_decision_engine, get_provider_config_manager
from app.interfaces.http.schemas import (
    CacheDeleteResponse,
    CacheEntryResponse,
    CacheStatsResponse,
    ChatRequest,
    ChatResponse,
    HealthResponse,
    OrionInsight,
    ProviderConfigItem,
    ProviderConfigResponse,
    ProviderOperationResponse,
    ProviderStatusResponse,
    ProviderSwitchRequest,
    RouterStatusResponse,
)


def _provider_status_response(status: ProviderStatus) -> ProviderStatusResponse:
    """Convert provider status metadata into the public HTTP schema."""
    return ProviderStatusResponse(
        current_provider=status.provider,
        configured=status.configured,
        connected=status.connected,
        model=status.model,
        status=status.status,
        execution_mode=status.execution_mode,
        base_url=status.base_url,
        api_key_masked=status.api_key_masked,
        last_tested_at=status.last_tested_at,
        latency_ms=status.latency_ms,
        message=status.message,
    )


def _provider_config_item(status: ProviderStatus) -> ProviderConfigItem:
    """Convert provider status metadata into a Developer Mode config item."""
    return ProviderConfigItem(
        provider=status.provider,
        configured=status.configured,
        connected=status.connected,
        model=status.model,
        status=status.status,
        execution_mode=status.execution_mode,
        base_url=status.base_url,
        api_key_masked=status.api_key_masked,
        last_tested_at=status.last_tested_at,
        latency_ms=status.latency_ms,
        message=status.message,
    )


def _provider_operation_response(result: ProviderOperationResult) -> ProviderOperationResponse:
    """Convert a provider operation result into the public HTTP schema."""
    status = result.status
    return ProviderOperationResponse(
        success=result.success,
        provider=status.provider,
        active_provider=result.active_provider,
        configured=status.configured,
        online=status.connected,
        connected=status.connected,
        model=status.model,
        status=status.status,
        execution_mode=status.execution_mode,
        base_url=status.base_url,
        api_key_masked=status.api_key_masked,
        last_tested_at=status.last_tested_at,
        latency_ms=status.latency_ms,
        message=result.message,
    )


def _first_routing_decision(trace: dict[str, object] | None) -> dict[str, object] | None:
    """Return the first safe routing decision from an execution trace."""
    decisions = trace.get("routing_decisions") if trace else None
    if isinstance(decisions, list) and decisions and isinstance(decisions[0], dict):
        return decisions[0]
    return None


def register_endpoints(app: FastAPI) -> None:
    """Register required HTTP endpoints on the FastAPI app."""

    @app.get("/health", response_model=HealthResponse)
    async def health_check() -> HealthResponse:
        """Return service health."""
        return HealthResponse(status="ok")

    @app.get("/provider/status", response_model=ProviderStatusResponse)
    async def provider_status(
        status: ProviderStatus = Depends(get_current_provider_status),
    ) -> ProviderStatusResponse:
        """Return active provider configuration status."""
        return _provider_status_response(status)

    @app.get("/provider/config", response_model=ProviderConfigResponse)
    async def provider_config(
        manager: ProviderConfigManager = Depends(get_provider_config_manager),
    ) -> ProviderConfigResponse:
        """Return safe Developer Mode provider configuration."""
        return ProviderConfigResponse(
            active_provider=manager.get_status().provider,
            execution_mode=manager.get_execution_mode(),
            providers=[_provider_config_item(status) for status in manager.list_statuses()],
        )

    @app.get("/router/status", response_model=RouterStatusResponse)
    async def router_status(
        manager: ProviderConfigManager = Depends(get_provider_config_manager),
    ) -> RouterStatusResponse:
        """Return safe Smart Model Router status and supported dimensions."""
        return RouterStatusResponse(
            execution_mode=manager.get_execution_mode(),
            active_provider=manager.get_status().provider,
            providers=[_provider_config_item(status) for status in manager.list_statuses()],
            supported_task_types=[str(task_type) for task_type in TaskType],
            supported_capabilities=[str(capability) for capability in Capability],
        )

    @app.get("/provider/local-policy")
    async def local_policy(request: Request, manager: ProviderConfigManager = Depends(get_provider_config_manager)):
        config = manager.get_provider_config("ollama")
        policy = LocalPolicy.read(manager.local_policy_path, request.app.state.settings.visitor_model or config.model)
        try:
            inventory = await OllamaProvider("", config.base_url or DEFAULT_OLLAMA_URL).inventory()
        except LLMProviderDiagnosticError:
            raise HTTPException(503, "Local model discovery unavailable.") from None
        return {"policy": policy, "inventory": policy.catalog(inventory)}

    @app.put("/provider/local-policy")
    async def save_local_policy(policy: LocalPolicy, manager: ProviderConfigManager = Depends(get_provider_config_manager)):
        policy.save(manager.local_policy_path)
        app.state.local_model_index.invalidate()
        return {"saved": True}

    @app.get("/provider/ollama/models")
    async def ollama_models(
        manager: ProviderConfigManager = Depends(get_provider_config_manager),
    ) -> dict[str, list[str]]:
        """Return installed eligible models from the local Ollama server."""
        try:
            return {"models": await manager.discover_ollama_models()}
        except LLMConfigurationError:
            raise HTTPException(status_code=400, detail="Ollama requires a loopback HTTP endpoint.") from None
        except LLMProviderDiagnosticError as exc:
            raise HTTPException(status_code=503, detail=exc.failure.value) from None

    @app.post("/provider/test", response_model=ProviderOperationResponse)
    async def provider_test(
        request: ProviderSwitchRequest,
        manager: ProviderConfigManager = Depends(get_provider_config_manager),
    ) -> ProviderOperationResponse:
        """Test a provider configuration without activating it."""
        try:
            result = await manager.test_connection(
                provider=request.provider,
                api_key=request.api_key,
                model=request.model,
                base_url=request.base_url,
            )
        except LLMConfigurationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return _provider_operation_response(result)

    @app.post("/provider/switch", response_model=ProviderOperationResponse)
    async def provider_switch(
        request: ProviderSwitchRequest,
        manager: ProviderConfigManager = Depends(get_provider_config_manager),
    ) -> ProviderOperationResponse:
        """Activate a provider only after a successful connection test."""
        try:
            result = await manager.activate_provider(
                provider=request.provider,
                api_key=request.api_key,
                model=request.model,
                base_url=request.base_url,
                execution_mode=request.execution_mode,
            )
        except LLMConfigurationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return _provider_operation_response(result)

    @app.get("/cache/stats", response_model=CacheStatsResponse)
    async def cache_stats(cache_provider: CacheProvider = Depends(get_cache_provider)) -> CacheStatsResponse:
        """Return cache analytics."""
        stats = await cache_provider.stats()
        return CacheStatsResponse(
            hits=stats.hits,
            misses=stats.misses,
            entries=stats.entries,
            ttl_seconds=stats.ttl_seconds,
            estimated_api_calls_saved=stats.estimated_api_calls_saved,
            llm_calls=stats.llm_calls,
            average_cache_response_time_ms=stats.average_cache_response_time_ms,
            average_llm_response_time_ms=stats.average_llm_response_time_ms,
        )

    @app.get("/cache/entries", response_model=list[CacheEntryResponse])
    async def cache_entries(
        cache_provider: CacheProvider = Depends(get_cache_provider),
        settings: Settings = Depends(get_settings),
    ) -> list[CacheEntryResponse]:
        """Return active cache entries in development only."""
        if settings.environment.lower() != "development":
            raise HTTPException(status_code=403, detail="Cache entry inspection is available only in development.")

        entries = await cache_provider.entries()
        return [
            CacheEntryResponse(
                key=entry.key,
                value=entry.value,
                created_at=entry.created_at,
                expires_at=entry.expires_at,
                ttl_remaining_seconds=entry.ttl_remaining_seconds,
            )
            for entry in entries
        ]

    @app.delete("/cache", response_model=CacheDeleteResponse)
    async def clear_cache(cache_provider: CacheProvider = Depends(get_cache_provider)) -> CacheDeleteResponse:
        """Clear all cache entries."""
        await cache_provider.clear()
        return CacheDeleteResponse(deleted=True)

    @app.delete("/cache/{key:path}", response_model=CacheDeleteResponse)
    async def delete_cache_entry(
        key: str,
        cache_provider: CacheProvider = Depends(get_cache_provider),
    ) -> CacheDeleteResponse:
        """Delete a single cache entry by raw or normalized key."""
        deleted = await cache_provider.delete(key)
        return CacheDeleteResponse(deleted=deleted)

    @app.post("/chat", response_model=ChatResponse)
    async def chat(
        request: ChatRequest,
        http: Request,
        decision_engine: DecisionEngine = Depends(get_decision_engine),
    ) -> ChatResponse:
        """Route a message through the Decision Engine."""
        settings = http.app.state.settings
        if not request.message.strip() or len(request.message) > settings.chat_input_chars:
            raise HTTPException(422, "Message is empty or too long.")
        async with http.app.state.limits.admit():
            owner = http.state.identity[0]
            started = perf_counter()
            fact = (http.app.state.sessions.memory.exact_fact(owner, request.message)
                    if IntentDetector().detect(request.message).intent is Intent.GENERAL else None)
            if fact is not None:
                elapsed = round((perf_counter() - started) * 1000, 3)
                ambiguous = fact.value is None
                answer = ("Your saved memory contains conflicting values for that field. Which value should Orion use?"
                          if ambiguous else fact.value)
                response = ChatResponse(response=answer, orion_insight=OrionInsight(
                    intent="Memory clarification" if ambiguous else "Saved fact", handler="MemoryStorage",
                    provider="Local", used_llm=False, response_time_ms=round(elapsed),
                    reason="Conflicting saved values." if ambiguous else "One exact user-saved fact matched the named field.",
                    execution_method="CLARIFICATION" if ambiguous else "MEMORY",
                    execution_id=f"ORION-{uuid4().hex}", response_source="Memory",
                    memory_status="HIT", memory_hits=1, memory_retrieval_ms=elapsed, memory_stored_points=fact.stored_points,
                    memory_context_bytes=0, memory_items=[{k: v for k, v in point.items() if k != "value"}
                                                         for point in fact.points],
                    actual_tokens={"prompt_eval_count": 0, "eval_count": 0},
                ))
                _persist_turn(http, request, response)
                return response
            result = await decision_engine.answer(request.message)

        reply = result.response[:settings.chat_output_chars]
        executions = getattr(http.state, "local_executions", None)
        if not http.state.identity[1]:
            last = executions[-1] if executions else {}
            used = any(e["status"] == "Generated" for e in executions)
            response = ChatResponse(response=reply, orion_insight=OrionInsight(
                intent=result.insight.intent, handler=result.insight.handler,
                provider="Ollama" if last.get("model") else "Local", used_llm=used,
                response_time_ms=result.insight.response_time_ms, cre_used=result.insight.cre_used,
                execution_mode="AUTOMATIC", response_source=last.get("status", "Local"),
                selected_model=last.get("model") or ("CRE" if result.insight.cre_used and not executions else None),
                task_type=last.get("category") or result.insight.task_type or result.insight.intent,
                reason=last.get("reason", "Handled locally by Orion."), local_executions=executions,
                fallback_used=any(e["fallback"] for e in executions) or result.insight.fallback_used,
                cache_status="Hit" if last.get("status") == "Cached" else result.insight.cache_status,
                provider_time_ms=sum(e["latency_ms"] for e in executions),
            ))
            _execution_details(response.orion_insight, result.insight, executions, visitor=True)
            _persist_turn(http, request, response)
            return response

        response = ChatResponse(
            response=reply,
            orion_insight=OrionInsight(
                intent=result.insight.intent,
                handler=result.insight.handler,
                provider=result.insight.provider,
                used_llm=result.insight.used_llm,
                response_time_ms=result.insight.response_time_ms,
                reason=result.insight.reason,
                cache_status=result.insight.cache_status,
                response_source=result.insight.response_source,
                cache_lookup_time_ms=result.insight.cache_lookup_time_ms,
                provider_time_ms=result.insight.provider_time_ms,
                cre_used=result.insight.cre_used,
                reasoning_module=result.insight.reasoning_module,
                operation=result.insight.operation,
                reasoning_type=result.insight.reasoning_type,
                local_library_used=result.insight.local_library_used,
                reasoning_mode=result.insight.reasoning_mode,
                total_tasks=result.insight.total_tasks,
                local_tasks=result.insight.local_tasks,
                llm_tasks=result.insight.llm_tasks,
                execution_order=result.insight.execution_order,
                fallback_used=result.insight.fallback_used,
                tokens_saved=result.insight.tokens_saved,
                execution_id=result.insight.execution_id,
                execution_timeline=result.insight.execution_timeline,
                reasoning_explanation=result.insight.reasoning_explanation,
                performance_metrics=result.insight.performance_metrics,
                confidence=result.insight.confidence,
                execution_trace=result.insight.execution_trace,
                token_analytics=result.insight.token_analytics,
                execution_mode=result.insight.execution_mode,
                task_type=result.insight.task_type,
                required_capabilities=result.insight.required_capabilities,
                selected_model=result.insight.selected_model,
                routing_reason=result.insight.routing_reason,
                routing_score=result.insight.routing_score,
            ),
        )
        manual = getattr(http.state, "manual_executions", [])
        if manual:
            last = manual[-1]
            response.orion_insight.selected_model = last["model"]
            response.orion_insight.execution_mode = last["mode"]
            response.orion_insight.task_type = response.orion_insight.task_type or last["category"]
            response.orion_insight.local_executions = manual
        if executions is not None:
            response.orion_insight.local_executions = executions
            response.orion_insight.execution_mode = "AUTOMATIC"
            if executions:
                last = executions[-1]
                response.orion_insight.provider = "Ollama" if last["model"] else "Local"
                response.orion_insight.response_source = last["status"]
                response.orion_insight.cache_status = "Hit" if last["status"] == "Cached" else result.insight.cache_status
                response.orion_insight.selected_model = last["model"]
                response.orion_insight.task_type = last["category"]
                response.orion_insight.routing_reason = last["reason"]
                response.orion_insight.used_llm = any(e["status"] == "Generated" for e in executions)
                response.orion_insight.fallback_used |= any(e["fallback"] for e in executions)
        _execution_details(response.orion_insight, result.insight, executions or manual)
        _persist_turn(http, request, response)
        return response


def _persist_turn(http: Request, request: ChatRequest, response: ChatResponse) -> None:
    owner = http.state.identity[0]
    if not http.app.state.sessions.conversation.append(owner, request.conversation_id, request.message, response):
        raise HTTPException(409, "The conversation was deleted or the session expired.")
    http.app.state.drafts.discard(owner, request.conversation_id)


def _execution_details(report, insight, stages, *, visitor=False) -> None:
    """Attach measured execution details without exposing private trace data."""
    stages = stages or []
    report.context_optimization = [stage["context_optimization"] for stage in stages
                                   if "context_optimization" in stage] or None
    memory = [s for s in stages if "memory_status" in s]
    if memory:
        report.memory_status = "HIT" if any(s["memory_status"] == "HIT" for s in memory) else "MISS"
        report.memory_items = list({item["id"]: item for s in memory for item in s["memory_items"]}.values())
        report.memory_recent_turns = sorted({turn for s in memory for turn in s["memory_recent_turns"]})
        report.memory_hits = sum(s["memory_status"] == "HIT" for s in memory)
        report.memory_retrieval_ms = round(sum(s["memory_retrieval_ms"] for s in memory), 3)
        report.memory_stored_points = memory[-1]["memory_stored_points"]
        report.memory_context_bytes = sum(s["memory_context_bytes"] for s in memory)
    looked_up = [s for s in stages if s.get("cache_status") in {"Hit", "Miss"}]
    if looked_up:
        report.response_cache_hits = sum(s["cache_status"] == "Hit" for s in looked_up)
        report.response_cache_misses = sum(s["cache_status"] == "Miss" for s in looked_up)
        report.cache_lookup_time_ms = sum(s["cache_lookup_ms"] for s in looked_up)
    report.execution_id = insight.execution_id
    report.execution_timeline = [
        {**event, "description": "See execution status."} if visitor else event
        for event in (insight.execution_timeline or [])
    ]
    report.retrieval_latency_ms = insight.retrieval_latency_ms
    report.retrieved_at = insight.retrieved_at
    report.routing_latency_ms = round(sum(stage["routing_ms"] for stage in stages if "routing_ms" in stage), 3) if any(
        "routing_ms" in stage for stage in stages) else None
    if insight.web_sources:
        report.web_sources = list(insight.web_sources)
        report.provider = "Web Search"
        report.response_source = "WEB_SEARCH"
    report.execution_method = (
        "CACHE" if report.cache_status == "Hit" and not report.used_llm else
        "WEB_SEARCH" if insight.web_sources else "LLM" if report.used_llm else
        "CLARIFICATION" if any(s["status"] == "Clarification" for s in stages) else
        "CRE" if report.cre_used else "LOCAL"
    )
    generated = [s for s in stages if s["status"] == "Generated"]
    if generated and all("inference_ms" in stage for stage in generated):
        report.inference_latency_ms = sum(stage["inference_ms"] for stage in generated)
    if not report.used_llm and not any(s["status"] == "Failed" for s in stages):
        report.actual_tokens = {"prompt_eval_count": 0, "eval_count": 0}
    elif generated and not any(s["status"] == "Failed" for s in stages):
        report.actual_tokens = {key: sum(s["usage"][key] for s in generated)
                                for key in ("prompt_eval_count", "eval_count")
                                if all(key in s["usage"] for s in generated)} or None
