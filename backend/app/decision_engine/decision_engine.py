"""Purpose: coordinate message routing through the Decision Engine."""

from dataclasses import dataclass, replace
from datetime import UTC, datetime
import logging
from time import perf_counter
from typing import Mapping, Protocol
from uuid import uuid4

from app.core.errors import ApplicationError
from app.core.hybrid_reasoning import HybridReasoningEngine, HybridReasoningResult
from app.decision_engine.intent_detector import DetectedIntent, Intent, IntentDetector
from app.infrastructure.web_search import WebSearch, explicit_query, factual_query

logger = logging.getLogger(__name__)


class MessageHandler(Protocol):
    """Protocol shared by Decision Engine handlers."""

    async def handle(self, message: str) -> str:
        """Return a response for a user message."""


@dataclass(frozen=True)
class OrionInsight:
    """Decision metadata returned with every response."""

    intent: str
    handler: str
    provider: str
    used_llm: bool
    response_time_ms: int
    reason: str
    cache_status: str = "Bypassed"
    response_source: str = "Local"
    cache_lookup_time_ms: int = 0
    provider_time_ms: int = 0
    cre_used: bool = False
    reasoning_module: str | None = None
    operation: str | None = None
    reasoning_type: str | None = None
    local_library_used: str | None = None
    reasoning_mode: str | None = None
    total_tasks: int = 1
    local_tasks: int = 0
    llm_tasks: int = 0
    execution_order: list[str] | None = None
    fallback_used: bool = False
    tokens_saved: bool = False
    execution_id: str | None = None
    execution_timeline: list[dict[str, object]] | None = None
    reasoning_explanation: str | None = None
    performance_metrics: dict[str, object] | None = None
    confidence: int | None = None
    execution_trace: dict[str, object] | None = None
    token_analytics: dict[str, object] | None = None
    execution_mode: str | None = None
    task_type: str | None = None
    required_capabilities: list[str] | None = None
    selected_model: str | None = None
    routing_reason: str | None = None
    routing_score: int | None = None
    web_sources: tuple[dict[str, str], ...] = ()
    retrieved_at: str | None = None
    retrieval_latency_ms: float | None = None


@dataclass(frozen=True)
class DecisionResult:
    """Full Decision Engine result."""

    response: str
    insight: OrionInsight


class DecisionEngineError(ApplicationError):
    """Raised when the Decision Engine cannot route a message."""


class DecisionEngine:
    """Central coordinator that routes each message to the cheapest correct handler."""

    def __init__(
        self,
        intent_detector: IntentDetector,
        handlers: Mapping[Intent, MessageHandler],
        hybrid_reasoning_engine: HybridReasoningEngine | None = None,
        web_search: WebSearch | None = None,
        web_scope: str = "",
        automatic_web: bool = True,
    ) -> None:
        self._intent_detector = intent_detector
        self._handlers = handlers
        self._hybrid_reasoning_engine = hybrid_reasoning_engine
        self._web_search = web_search
        self._web_scope = web_scope
        self._automatic_web = automatic_web

    async def answer(self, message: str) -> DecisionResult:
        """Route a user message to the cheapest correct handler."""
        start_time = perf_counter()
        logger.info("Incoming Request")
        started = datetime.now(UTC).isoformat()
        detected = self._intent_detector.detect(message) if self._web_search else None
        query = None
        if detected and detected.intent is Intent.GENERAL:
            query = explicit_query(message) or (factual_query(message) if self._automatic_web else None)
        events = []
        retrieval_ms = None

        if self._web_search and query:
            retrieval_started = datetime.now(UTC).isoformat()
            tick = perf_counter()
            retrieval = await self._web_search.retrieve(query, self._web_scope)
            retrieval_ms = round((perf_counter() - tick) * 1000, 3)
            events.append(dict(component="Retrieval cache" if retrieval and retrieval.cached else "Web Search",
                               description="Attributed results found." if retrieval else "No usable web result.",
                               status="COMPLETED" if retrieval else "FAILED", execution_type="SYSTEM",
                               start_time=retrieval_started, end_time=datetime.now(UTC).isoformat(),
                               duration_ms=round(retrieval_ms)))
        else:
            retrieval = None
        if retrieval:
            result = DecisionResult(retrieval.text, OrionInsight(
                intent="Factual Retrieval", handler="WebSearch", provider="Web Search", used_llm=False,
                response_time_ms=self._elapsed_ms(start_time), reason="Attributed search results; no model invoked.",
                cache_status="Hit" if retrieval.cached else "Miss", response_source="WEB_SEARCH",
                web_sources=tuple({"title": hit.title, "url": hit.url} for hit in retrieval.sources),
                retrieved_at=retrieval.retrieved_at,
            ))
        else:
            fallback_started = datetime.now(UTC).isoformat()
            tick = perf_counter()
            result = await self._answer(message, start_time, detected)
            if result.insight.execution_timeline:
                events.extend(result.insight.execution_timeline)
            else:
                events.append(dict(component=result.insight.handler, description="Request handler completed.",
                                   status="COMPLETED", execution_type="LLM" if result.insight.used_llm else "LOCAL",
                                   start_time=fallback_started if events else started,
                                   end_time=datetime.now(UTC).isoformat(), duration_ms=self._elapsed_ms(tick)))
        return replace(result, insight=replace(
            result.insight, execution_id=result.insight.execution_id or f"ORION-{uuid4().hex}",
            execution_timeline=[dict(event, step_number=i) for i, event in enumerate(events, 1)],
            retrieval_latency_ms=retrieval_ms, response_time_ms=self._elapsed_ms(start_time),
        ))

    async def _answer(self, message: str, start_time: float, detected: DetectedIntent | None) -> DecisionResult:
        if self._hybrid_reasoning_engine is not None:
            try:
                hybrid_result = await self._hybrid_reasoning_engine.execute(message)
            except ApplicationError:
                raise
            except Exception:
                logger.exception("Hybrid Reasoning Engine failed unexpectedly.")
                hybrid_result = None
            if hybrid_result is not None and hybrid_result.handled:
                return self._result_from_hybrid(hybrid_result, start_time)

        detected_intent = detected or self._intent_detector.detect(message)
        intent = detected_intent.intent
        logger.info("Detected Intent = %s", intent.display_name)

        handler = self._select_handler(intent)
        if handler is None:
            raise DecisionEngineError(f"No handler configured for intent: {intent.display_name}")

        handler_name = handler.__class__.__name__
        logger.info("Selected Handler = %s", handler_name)

        try:
            response = await handler.handle(detected_intent.handler_input)
            if self._requires_llm_fallback(handler, intent):
                fallback_handler = self._handlers.get(Intent.GENERAL)
                if fallback_handler is None:
                    raise DecisionEngineError("No general handler configured for CRE fallback.")
                logger.info("CRE fallback requested; Selected Handler = %s", fallback_handler.__class__.__name__)
                response = await fallback_handler.handle(message)
                handler = fallback_handler
                handler_name = fallback_handler.__class__.__name__
                detected_intent = DetectedIntent(intent=Intent.GENERAL, handler_input=message)
        except ApplicationError as exc:
            logger.error("Decision Engine handler failed: %s", exc)
            raise
        except Exception:
            logger.exception("Decision Engine handler failed unexpectedly.")
            raise

        used_llm = self._uses_llm(handler)
        provider = self._provider_for(handler, used_llm)
        cache_status = self._cache_status_for(handler)
        response_source = self._response_source_for(handler, provider)
        response_time_ms = self._elapsed_ms(start_time)

        self._log_execution(provider, cache_status, response_source, used_llm, self._cre_used(handler), response_time_ms)

        return DecisionResult(
            response=response,
            insight=OrionInsight(
                intent=self._insight_intent(detected_intent),
                handler=handler_name,
                provider=provider,
                used_llm=used_llm,
                response_time_ms=response_time_ms,
                reason=self._reason_for(detected_intent, cache_status, handler),
                cache_status=cache_status,
                response_source=response_source,
                cache_lookup_time_ms=self._cache_lookup_time_for(handler),
                provider_time_ms=self._provider_time_for(handler),
                cre_used=self._cre_used(handler),
                reasoning_module=self._reasoning_module_for(handler),
                operation=self._operation_for(handler),
                reasoning_type=self._reasoning_type_for(handler),
                local_library_used=self._local_library_used_for(handler),
                reasoning_mode="LOCAL_ONLY" if self._cre_used(handler) else None,
                local_tasks=1 if self._cre_used(handler) else 0,
                llm_tasks=1 if used_llm else 0,
                execution_order=[self._operation_for(handler)] if self._operation_for(handler) else None,
            ),
        )

    def _result_from_hybrid(self, result: HybridReasoningResult, start_time: float) -> DecisionResult:
        """Build a DecisionResult from an HRE result."""
        response_time_ms = self._elapsed_ms(start_time)
        report = result.explainability_report
        first_local = next((record for record in result.records if record.source == "CRE"), None)
        routing_decision = result.routing_decisions[0] if result.routing_decisions else None
        used_llm = result.llm_tasks > 0
        general_handler = self._handlers.get(Intent.GENERAL)
        provider = self._provider_for(general_handler, used_llm) if used_llm and general_handler else "Local"
        cache_status = self._cache_status_for(general_handler) if used_llm and general_handler else "Bypassed"
        cache_lookup_time_ms = self._cache_lookup_time_for(general_handler) if used_llm and general_handler else 0
        provider_time_ms = self._provider_time_for(general_handler) if used_llm and general_handler else 0
        if result.reasoning_mode == "HYBRID":
            source = "Hybrid Reasoning Engine"
        elif first_local:
            source = "CRE"
        elif general_handler:
            source = self._response_source_for(general_handler, provider)
        else:
            source = provider
        self._log_execution(provider, cache_status, source, used_llm, first_local is not None, response_time_ms)
        return DecisionResult(
            response=result.response,
            insight=OrionInsight(
                intent="Hybrid" if result.reasoning_mode == "HYBRID" else ("Calculator" if first_local else "General"),
                handler="HybridReasoningEngine",
                provider=provider,
                used_llm=used_llm,
                response_time_ms=response_time_ms,
                reason=self._hybrid_reason(result),
                cache_status=cache_status,
                response_source=source,
                cache_lookup_time_ms=cache_lookup_time_ms,
                provider_time_ms=provider_time_ms,
                cre_used=first_local is not None,
                reasoning_module=first_local.module if first_local else None,
                operation=first_local.operation if first_local else None,
                reasoning_type=first_local.reasoning_type if first_local else None,
                local_library_used=first_local.local_library_used if first_local else None,
                reasoning_mode=str(result.reasoning_mode),
                total_tasks=result.total_tasks,
                local_tasks=result.local_tasks,
                llm_tasks=result.llm_tasks,
                execution_order=result.execution_order,
                fallback_used=result.fallback_used,
                tokens_saved=result.tokens_saved,
                execution_id=report.execution_id if report else None,
                execution_timeline=[event.to_dict() for event in report.execution_timeline] if report else None,
                reasoning_explanation=report.reasoning_explanation if report else None,
                performance_metrics=report.performance_metrics.to_dict() if report else None,
                confidence=report.confidence if report else None,
                execution_trace=report.trace.to_dict() if report else None,
                token_analytics=report.token_analytics.to_dict() if report else None,
                execution_mode=self._routing_value(routing_decision, "mode"),
                task_type=self._routing_value(routing_decision, "task_type"),
                required_capabilities=self._routing_list(routing_decision, "required_capabilities"),
                selected_model=self._routing_value(routing_decision, "selected_model"),
                routing_reason=self._routing_value(routing_decision, "reason"),
                routing_score=self._routing_int(routing_decision, "score"),
            ),
        )

    def _routing_value(self, decision: dict[str, object] | None, key: str) -> str | None:
        """Return a string value from a safe router decision."""
        value = decision.get(key) if decision else None
        return str(value) if value is not None else None

    def _routing_list(self, decision: dict[str, object] | None, key: str) -> list[str] | None:
        """Return a string list from a safe router decision."""
        value = decision.get(key) if decision else None
        if isinstance(value, list):
            return [str(item) for item in value]
        return None

    def _routing_int(self, decision: dict[str, object] | None, key: str) -> int | None:
        """Return an integer value from a safe router decision."""
        value = decision.get(key) if decision else None
        return int(value) if isinstance(value, int) else None

    def _hybrid_reason(self, result: HybridReasoningResult) -> str:
        """Return a user-safe reason for HRE routing."""
        if result.fallback_used:
            return "Hybrid reasoning used provider fallback after local recovery."
        if result.reasoning_mode == "HYBRID":
            return "Hybrid reasoning combined local computation with minimal LLM work."
        if result.local_tasks:
            return "Hybrid reasoning solved the request locally."
        return "Hybrid reasoning routed the request to the provider."

    def _select_handler(self, intent: Intent) -> MessageHandler | None:
        """Select the handler for an intent, falling back to the general handler."""
        return self._handlers.get(intent) or self._handlers.get(Intent.GENERAL)

    def _requires_llm_fallback(self, handler: MessageHandler, intent: Intent) -> bool:
        """Return whether a non-general handler requested the existing LLM fallback path."""
        return intent is not Intent.GENERAL and bool(getattr(handler, "last_requires_llm_fallback", False))

    def _uses_llm(self, handler: MessageHandler) -> bool:
        """Return whether a handler called the LLM for this request."""
        if hasattr(handler, "last_used_llm"):
            return bool(getattr(handler, "last_used_llm"))
        return bool(getattr(handler, "calls_llm", False))

    def _provider_for(self, handler: MessageHandler, used_llm: bool) -> str:
        """Return provider metadata for the selected handler."""
        if hasattr(handler, "last_provider"):
            return str(getattr(handler, "last_provider"))
        if not used_llm:
            return "Local"
        return str(getattr(handler, "provider_name", "Configured Provider"))

    def _cache_status_for(self, handler: MessageHandler) -> str:
        """Return cache status for response metadata."""
        return str(getattr(handler, "last_cache_status", "Bypassed"))

    def _response_source_for(self, handler: MessageHandler, provider: str) -> str:
        """Return the source that produced the response."""
        return str(getattr(handler, "last_response_source", provider))

    def _cache_lookup_time_for(self, handler: MessageHandler) -> int:
        """Return cache lookup timing for response metadata."""
        return int(getattr(handler, "last_cache_lookup_time_ms", 0))

    def _provider_time_for(self, handler: MessageHandler) -> int:
        """Return provider timing for response metadata."""
        return int(getattr(handler, "last_provider_time_ms", 0))

    def _cre_used(self, handler: MessageHandler) -> bool:
        """Return whether the CRE produced the response."""
        return bool(getattr(handler, "last_cre_used", False))

    def _reasoning_module_for(self, handler: MessageHandler) -> str | None:
        """Return the CRE module that produced the response when available."""
        value = getattr(handler, "last_reasoning_module", None)
        return str(value) if value else None

    def _operation_for(self, handler: MessageHandler) -> str | None:
        """Return the CRE operation that produced the response when available."""
        value = getattr(handler, "last_operation", None)
        return str(value) if value else None

    def _reasoning_type_for(self, handler: MessageHandler) -> str | None:
        """Return the CRE reasoning type that produced the response when available."""
        value = getattr(handler, "last_reasoning_type", None)
        return str(value) if value else None

    def _local_library_used_for(self, handler: MessageHandler) -> str | None:
        """Return the local library used by CRE when available."""
        value = getattr(handler, "last_local_library_used", None)
        return str(value) if value else None

    def _elapsed_ms(self, start_time: float) -> int:
        """Return elapsed time in rounded milliseconds."""
        return round((perf_counter() - start_time) * 1000)

    def _insight_intent(self, detected_intent: DetectedIntent) -> str:
        """Return display intent for response metadata."""
        if detected_intent.intent is Intent.CALCULATOR:
            return "Calculator"
        return detected_intent.intent.display_name

    def _reason_for(self, detected_intent: DetectedIntent, cache_status: str, handler: MessageHandler) -> str:
        """Return a user-safe explanation for the selected route."""
        handler_reason = getattr(handler, "last_reason", None)
        if handler_reason:
            return str(handler_reason)
        if detected_intent.intent is Intent.GENERAL and cache_status == "Hit":
            return "Cached LLM response reused."
        if detected_intent.intent is Intent.GENERAL and cache_status == "Miss":
            return "Cache miss; general request required an AI answer."
        reasons = {
            Intent.GREETING: "Greeting detected.",
            Intent.CALCULATOR: "CRE mathematical reasoning detected.",
            Intent.LOCAL_KNOWLEDGE: "Local knowledge template matched.",
            Intent.GENERAL: "General request requires an AI answer.",
        }
        return reasons[detected_intent.intent]

    def _log_execution(self, provider: str, cache_status: str, source: str, used_llm: bool, cre_used: bool, response_time_ms: int) -> None:
        """Log the selected execution path."""
        logger.info("Provider Used = %s", provider)
        logger.info("Cache Status = %s", cache_status)
        logger.info("Response Source = %s", source)
        logger.info("LLM Used = %s", "Yes" if used_llm else "No")
        logger.info("CRE Used = %s", "Yes" if cre_used else "No")
        logger.info("Response Time = %s ms", response_time_ms)



