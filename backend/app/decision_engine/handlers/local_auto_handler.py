"""Request-scoped binding between router decisions, cache identity and Ollama execution."""

from time import perf_counter
import json

from app.application.services.chat_service import ChatService
from app.core.context_optimization import model_budget, optimize_context
from app.core.errors import LLMProviderDiagnosticError
from app.core.hybrid_reasoning.models import DecomposedTask, TaskExecutionType
from app.core.model_router.models import RoutingDecision
from app.decision_engine.handlers.llm_handler import LLMHandler
from app.infrastructure.llm.providers.ollama_provider import OllamaProvider


class LocalAutoHandler(LLMHandler):
    """Only construct a local adapter for an approved, discovered per-task model."""

    def __init__(self, router, policy, base_url, visitor, session_id, cache, model_index=None, memory=None,
                 conversation_id="default", history=None, original_question=None):
        self.router = router
        self.policy = policy
        self.base_url = base_url
        self.visitor = visitor
        self.session_id = session_id
        self.inventory_snapshot = None
        self.executions = []
        self.adapter = None
        self.scope = ""
        self.model_index = model_index
        self.memory = memory
        self.history = history
        self.original_question = original_question
        self.conversation_id = conversation_id
        super().__init__(lambda *_: ChatService(self.adapter), lambda *_: "Ollama", cache,
                         cache_scope=lambda *_: self.scope)

    async def inventory(self):
        if self.inventory_snapshot is None:
            self.inventory_snapshot = await OllamaProvider("", self.base_url).inventory()
        return self.inventory_snapshot

    async def route(self, task):
        async def select(category):
            return await self.model_index.select(self.base_url, self.inventory, self.policy, category, self.visitor)
        return await self.router.local_auto_route(
            task, self.policy, self.inventory, self.visitor, select if self.model_index is not None else None,
        )

    @property
    def completed(self) -> bool:
        return self.executions[-1]["status"] in ("Generated", "Cached", "Clarification")

    @property
    def generated(self) -> bool:
        return self.executions[-1]["status"] == "Generated"

    async def handle(self, message: str, provider: str | None = None) -> str:
        task = DecomposedTask(message, "generation", TaskExecutionType.LLM)
        return await self.execute_decision(message, await self.route(task))

    async def execute_decision(self, prompt: str, decision: RoutingDecision) -> str:
        model = decision.selected_model
        entry = dict(category=decision.metadata.get("category", decision.task_type.value),
                     model=None, provider="Ollama", mode="AUTOMATIC", location="Local",
                     reason=decision.reason, fallback=bool(decision.metadata.get("local_fallback")),
                     status="Unavailable", latency_ms=0, usage={},
                     routing_ms=decision.metadata.get("routing_ms", 0))
        self.executions.append(entry)
        if not model or decision.selected_provider != "ollama":
            self._reset_execution_metadata(None)
            self.last_used_llm = False
            return decision.reason
        digest = decision.metadata.get("digest")
        budget = model_budget(model)
        self.scope = json.dumps(["local-auto", self.visitor, self.session_id, self.conversation_id,
                                 self.base_url, model, digest, budget.window, budget.reply_tokens])
        question = self.original_question or prompt
        context = optimize_context(
            prompt, question, budget,
            lambda: self.memory(self.session_id, question) if self.memory else None,
            lambda: self.history(self.session_id, question) if self.history else [],
        )
        entry["context_optimization"] = context.metrics
        if context.stored_points is not None:
            entry.update(memory_retrieval_ms=context.memory_retrieval_ms,
                         memory_stored_points=context.stored_points,
                         memory_status="HIT" if context.points or context.conflicts else "MISS",
                         memory_items=[{k: v for k, v in point.items() if k != "value"} for point in context.points],
                         memory_recent_turns=context.recent_turns,
                         memory_context_bytes=context.metrics["optimized_context_bytes"])
        if context.conflicts:
            self._reset_execution_metadata(None)
            self.last_used_llm = False
            answer = "Your saved memory has conflicting values. Which value should Orion use?"
            entry.update(reason=answer, status="Clarification", provider="Local")
            return answer
        if len(context.prompt.encode()) > budget.input_budget:
            self._reset_execution_metadata(None)
            self.last_used_llm = False
            answer = "This prompt exceeds the local model's context budget. Split it into smaller requests."
            entry.update(reason=answer, status="Unavailable", provider="Local")
            return answer
        self.adapter = OllamaProvider(model, self.base_url, expected_digest=digest)
        started = perf_counter()
        try:
            answer = await super().handle(context.prompt, "ollama",
                                          use_cache=context.prompt == prompt and context.metrics["classification"]
                                          in {"independent", "complex reasoning"})
        except LLMProviderDiagnosticError as exc:
            if self.model_index is not None:
                self.model_index.invalidate()
            entry.update(reason=exc.failure.value, status="Failed")
            return exc.failure.value
        finally:
            entry["latency_ms"] = round((perf_counter() - started) * 1000)
            entry["cache_status"] = self.last_cache_status
            entry["cache_lookup_ms"] = self.last_cache_lookup_time_ms
        entry.update(model=model, status="Generated" if self.last_used_llm else "Cached",
                     usage=self.adapter.usage.copy())
        if self.last_used_llm:
            entry["inference_ms"] = self.last_provider_time_ms
        return answer
