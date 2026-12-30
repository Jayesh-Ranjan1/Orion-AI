"""Purpose: orchestrate local CRE tasks, routed provider fallback, and reports."""

from collections.abc import Awaitable, Callable
import logging
from time import perf_counter
from typing import Any

from app.core.errors import ApplicationError
from app.core.explainability import ExplainabilityEngine
from app.core.explainability.models import ExecutionEvent, ExecutionEventStatus, ExecutionEventType, utc_now_iso
from app.core.hybrid_reasoning.decomposer import TaskDecomposer
from app.core.hybrid_reasoning.difficulty import DifficultyAnalyzer
from app.core.hybrid_reasoning.models import (
    DecomposedTask,
    HybridReasoningResult,
    ReasoningMode,
    TaskExecutionRecord,
    TaskExecutionType,
)
from app.core.hybrid_reasoning.planner import ExecutionPlanner
from app.core.hybrid_reasoning.prompt_builder import MinimalPromptBuilder
from app.core.hybrid_reasoning.result_merger import ResultMerger
from app.core.model_router.models import RoutingDecision
from app.core.model_router.router import SmartModelRouter
from app.core.reasoning.engine import ComputationalReasoningEngine

LLMExecutor = Callable[..., Awaitable[str]]
logger = logging.getLogger("app.core.hybrid_reasoning")


class HybridReasoningEngine:
    """Coordinate local CRE, Smart Router decisions, LLM tasks, and EOE reports."""

    def __init__(
        self,
        llm_executor: LLMExecutor,
        cre: ComputationalReasoningEngine | None = None,
        decomposer: TaskDecomposer | None = None,
        difficulty_analyzer: DifficultyAnalyzer | None = None,
        planner: ExecutionPlanner | None = None,
        prompt_builder: MinimalPromptBuilder | None = None,
        result_merger: ResultMerger | None = None,
        explainability_engine: ExplainabilityEngine | None = None,
        model_router: SmartModelRouter | None = None,
        local_auto=None,
    ) -> None:
        """Create an HRE with injectable orchestration components."""
        self._llm_executor = llm_executor
        self._cre = cre or ComputationalReasoningEngine()
        self._decomposer = decomposer or TaskDecomposer()
        self._difficulty_analyzer = difficulty_analyzer or DifficultyAnalyzer()
        self._planner = planner or ExecutionPlanner()
        self._prompt_builder = prompt_builder or MinimalPromptBuilder()
        self._result_merger = result_merger or ResultMerger()
        self._explainability_engine = explainability_engine or ExplainabilityEngine()
        self._model_router = model_router
        self._local_auto = local_auto

    async def execute(self, prompt: str) -> HybridReasoningResult:
        """Execute a prompt through local, routed provider, or hybrid orchestration."""
        execution_id = self._explainability_engine.next_execution_id()
        started_at = perf_counter()
        events: list[ExecutionEvent] = []
        optimized_prompts: list[str] = []
        logger.info("HRE execution started execution_id=%s", execution_id)

        self._record_system_event(events, execution_id, "Intent Analysis", "Analyzed request for local and provider-capable work.")
        decomposition_start = perf_counter()
        decomposition_time = utc_now_iso()
        tasks = self._decomposer.decompose(prompt)
        self._append_event(
            events,
            execution_id,
            "Task Decomposition",
            f"Split request into {len(tasks)} executable task(s).",
            ExecutionEventType.SYSTEM,
            ExecutionEventStatus.COMPLETED,
            decomposition_time,
            decomposition_start,
        )
        if not tasks:
            return HybridReasoningResult(handled=False, response="", reasoning_mode=ReasoningMode.LLM_ONLY, records=[])

        routing_start = perf_counter()
        routing_time = utc_now_iso()
        routing_decisions = (
            {task.id: await self._local_auto.route(task) for task in tasks}
            if self._local_auto else self._route_tasks(tasks)
        )
        self._append_event(
            events,
            execution_id,
            "Smart Model Router",
            self._routing_summary(routing_decisions),
            ExecutionEventType.SYSTEM,
            ExecutionEventStatus.COMPLETED,
            routing_time,
            routing_start,
        )

        planning_start = perf_counter()
        planning_time = utc_now_iso()
        ordered_tasks = self._planner.plan(tasks)
        self._append_event(
            events,
            execution_id,
            "Execution Planning",
            "Resolved task order and dependencies.",
            ExecutionEventType.SYSTEM,
            ExecutionEventStatus.COMPLETED,
            planning_time,
            planning_start,
        )

        records: list[TaskExecutionRecord] = []
        fallback_used = False
        tokens_saved = False

        for task in ordered_tasks:
            decision = routing_decisions.get(task.id)
            self._difficulty_analyzer.analyze(task)
            if task.execution_type is TaskExecutionType.LOCAL:
                record = await self._execute_local(task, prompt, events, execution_id, decision)
                fallback_used = fallback_used or record.fallback_used
                records.append(record)
                continue

            if decision is not None and not decision.can_execute and not self._local_auto:
                records.append(self._blocked_provider_record(task, decision))
                continue

            llm_prompt = self._prompt_builder.build(task, records, prompt)
            optimized_prompts.append(llm_prompt)
            tokens_saved = tokens_saved or llm_prompt.strip() != prompt.strip()
            records.append(await self._execute_llm(task, llm_prompt, events, execution_id, decision))

        merge_start = perf_counter()
        merge_time = utc_now_iso()
        response = self._result_merger.merge(records)
        self._append_event(
            events,
            execution_id,
            "Result Merge",
            "Merged local, routed provider, and fallback outputs into one response.",
            ExecutionEventType.SYSTEM,
            ExecutionEventStatus.COMPLETED,
            merge_time,
            merge_start,
        )

        result = HybridReasoningResult(
            handled=True,
            response=response,
            reasoning_mode=self._reasoning_mode(records),
            records=records,
            fallback_used=fallback_used or any(record.fallback_used for record in records),
            tokens_saved=tokens_saved or any(not record.used_llm for record in records),
        )
        report = self._explainability_engine.build_report(
            execution_id=execution_id,
            original_prompt=prompt,
            optimized_prompts=optimized_prompts,
            result=result,
            timeline=events,
            total_execution_time_ms=round((perf_counter() - started_at) * 1000),
            provider_selected=self._provider_selected(result),
        )
        logger.info("HRE execution completed execution_id=%s reasoning_mode=%s", execution_id, result.reasoning_mode)
        return HybridReasoningResult(
            handled=result.handled,
            response=result.response,
            reasoning_mode=result.reasoning_mode,
            records=result.records,
            fallback_used=result.fallback_used,
            tokens_saved=result.tokens_saved,
            explainability_report=report,
        )

    async def _execute_local(
        self,
        task: DecomposedTask,
        original_prompt: str,
        events: list[ExecutionEvent],
        execution_id: str,
        decision: RoutingDecision | None,
    ) -> TaskExecutionRecord:
        """Execute one local CRE task with graceful provider fallback on failure."""
        started_at = perf_counter()
        start_time = utc_now_iso()
        try:
            logger.info("CRE execution started execution_id=%s operation=%s", execution_id, task.operation)
            result = self._cre.execute(task.prompt)
            if result.success and result.answer is not None:
                component = result.module or "CRE"
                self._append_event(
                    events,
                    execution_id,
                    component,
                    f"Executed local operation {result.metadata.get('operation', task.operation)}.",
                    ExecutionEventType.LOCAL,
                    ExecutionEventStatus.COMPLETED,
                    start_time,
                    started_at,
                )
                return TaskExecutionRecord(
                    task=task,
                    output=result.answer,
                    success=True,
                    source="CRE",
                    used_llm=False,
                    module=result.module,
                    operation=str(result.metadata.get("operation", task.operation)),
                    reasoning_type=str(result.metadata.get("reasoning_type", "Computational")),
                    local_library_used=self._optional_string(result.metadata.get("local_library_used")),
                    processing_time_ms=result.processing_time_ms,
                    metadata=result.metadata,
                    routing_decision=decision.to_dict() if decision else None,
                )
            reason = result.unsupported_reason or "CRE could not solve the local task."
        except Exception as exc:
            reason = str(exc) or exc.__class__.__name__

        self._append_event(
            events,
            execution_id,
            "CRE Fallback",
            f"Local execution failed: {reason}",
            ExecutionEventType.SYSTEM,
            ExecutionEventStatus.RECOVERED,
            start_time,
            started_at,
        )
        fallback_prompt = self._prompt_builder.build_recovery_prompt(task, reason, original_prompt)
        if self._local_auto:
            decision = await self._local_auto.route(DecomposedTask(original_prompt, "recovery", TaskExecutionType.LLM))
        provider_started_at = perf_counter()
        provider_start_time = utc_now_iso()
        try:
            fallback_output = await self._call_llm(fallback_prompt, decision)
            status = ExecutionEventStatus.RECOVERED
            output = fallback_output
            success = True
            error: str | None = None
            if self._local_auto and not self._local_auto.completed:
                success, status, error = False, ExecutionEventStatus.FAILED, output
        except ApplicationError as exc:
            status = ExecutionEventStatus.FAILED
            output = self._friendly_provider_error(has_local_context=False)
            success = False
            error = str(exc) or exc.__class__.__name__
        self._append_event(
            events,
            execution_id,
            "Provider Fallback",
            "Routed unresolved local task to provider fallback.",
            ExecutionEventType.LLM,
            status,
            provider_start_time,
            provider_started_at,
        )
        metadata: dict[str, Any] = {"fallback_reason": reason}
        if error:
            metadata["error"] = error
        return TaskExecutionRecord(
            task=task,
            output=output,
            success=success,
            source="Provider Fallback",
            used_llm=self._local_auto.generated if self._local_auto else True,
            fallback_used=True,
            operation=task.operation,
            processing_time_ms=round((perf_counter() - started_at) * 1000),
            metadata=metadata,
            routing_decision=decision.to_dict() if decision else None,
        )

    async def _execute_llm(
        self,
        task: DecomposedTask,
        prompt: str,
        events: list[ExecutionEvent],
        execution_id: str,
        decision: RoutingDecision | None,
    ) -> TaskExecutionRecord:
        """Execute one routed provider-backed language task."""
        started_at = perf_counter()
        start_time = utc_now_iso()
        logger.info("Provider execution started execution_id=%s operation=%s", execution_id, task.operation)
        try:
            output = await self._call_llm(prompt, decision)
            status = ExecutionEventStatus.COMPLETED
            success = True
            metadata: dict[str, Any] = {"prompt": prompt}
            if self._local_auto and not self._local_auto.completed:
                success, status = False, ExecutionEventStatus.FAILED
                metadata["error"] = output
        except ApplicationError as exc:
            status = ExecutionEventStatus.FAILED
            success = False
            output = self._friendly_provider_error(has_local_context=bool(task.depends_on))
            metadata = {"prompt": prompt, "error": str(exc) or exc.__class__.__name__}
        if decision:
            metadata["routing_decision"] = decision.to_dict()
        self._append_event(
            events,
            execution_id,
            "Provider Execution",
            self._provider_event_description(task, decision),
            ExecutionEventType.LLM,
            status,
            start_time,
            started_at,
        )
        return TaskExecutionRecord(
            task=task,
            output=output,
            success=success,
            source="Provider",
            used_llm=self._local_auto.generated if self._local_auto else True,
            operation=task.operation,
            processing_time_ms=round((perf_counter() - started_at) * 1000),
            metadata=metadata,
            routing_decision=decision.to_dict() if decision else None,
        )

    async def _call_llm(self, prompt: str, decision: RoutingDecision | None) -> str:
        """Call provider executor with router-selected provider when supported."""
        if self._local_auto and decision:
            return await self._local_auto.execute_decision(prompt, decision)
        provider = decision.selected_provider if decision and decision.selected_provider != "Local" else None
        if provider:
            try:
                return await self._llm_executor(prompt, provider)
            except TypeError:
                return await self._llm_executor(prompt)
        return await self._llm_executor(prompt)

    def _blocked_provider_record(self, task: DecomposedTask, decision: RoutingDecision) -> TaskExecutionRecord:
        """Return a user-safe record when provider execution is blocked by policy."""
        return TaskExecutionRecord(
            task=task,
            output="Orion is in Local Only mode and no local deterministic module can complete this request yet.",
            success=False,
            source="Smart Model Router",
            used_llm=False,
            operation=task.operation,
            metadata={"routing_decision": decision.to_dict(), "error": decision.reason},
            routing_decision=decision.to_dict(),
        )

    def _route_tasks(self, tasks: list[DecomposedTask]) -> dict[str, RoutingDecision]:
        """Route tasks when a Smart Model Router is configured."""
        if self._model_router is None:
            return {}
        return {task.id: self._model_router.route(task) for task in tasks}

    def _routing_summary(self, decisions: dict[str, RoutingDecision]) -> str:
        """Return a concise observable routing summary."""
        if not decisions:
            return "Smart Model Router not configured; using existing execution behavior."
        provider_decisions = [decision for decision in decisions.values() if decision.requires_llm]
        if not provider_decisions:
            return "All tasks can execute locally before provider fallback."
        providers = ", ".join(sorted({decision.selected_provider or "None" for decision in provider_decisions}))
        return f"Selected routed provider stage(s): {providers}."

    def _provider_event_description(self, task: DecomposedTask, decision: RoutingDecision | None) -> str:
        """Return a Mission Report-safe provider execution description."""
        if decision is None:
            return f"Executed language task {task.operation} with provider path."
        return f"Executed {task.operation} using {decision.selected_provider}/{decision.selected_model}: {decision.reason}"

    def _provider_selected(self, result: HybridReasoningResult) -> str:
        """Return provider selected for explainability trace."""
        for decision in result.routing_decisions:
            provider = decision.get("selected_provider")
            if provider and provider != "Local":
                return str(provider)
        return "Configured Provider" if result.llm_tasks else "Local"

    def _record_system_event(self, events: list[ExecutionEvent], execution_id: str, component: str, description: str) -> None:
        """Record a quick system timeline event."""
        started_at = perf_counter()
        start_time = utc_now_iso()
        self._append_event(events, execution_id, component, description, ExecutionEventType.SYSTEM, ExecutionEventStatus.COMPLETED, start_time, started_at)

    def _append_event(
        self,
        events: list[ExecutionEvent],
        execution_id: str,
        component: str,
        description: str,
        execution_type: ExecutionEventType,
        status: ExecutionEventStatus,
        start_time: str,
        started_at: float,
    ) -> None:
        """Append one event and write a structured log entry with the execution ID."""
        event = self._explainability_engine.event(
            step_number=len(events) + 1,
            component=component,
            description=description,
            execution_type=execution_type,
            status=status,
            start_time=start_time,
            duration_ms=round((perf_counter() - started_at) * 1000),
        )
        events.append(event)
        logger.info(
            "EOE timeline event execution_id=%s step=%s component=%s status=%s duration_ms=%s",
            execution_id,
            event.step_number,
            component,
            status,
            event.duration_ms,
        )

    def _reasoning_mode(self, records: list[TaskExecutionRecord]) -> ReasoningMode:
        """Return the overall reasoning mode for executed records."""
        has_local = any(not record.used_llm for record in records)
        has_llm = any(record.used_llm for record in records)
        if has_local and has_llm:
            return ReasoningMode.HYBRID
        if has_local:
            return ReasoningMode.LOCAL_ONLY
        return ReasoningMode.LLM_ONLY

    def _friendly_provider_error(self, has_local_context: bool) -> str:
        """Return a user-safe provider failure explanation."""
        if has_local_context:
            return "Orion completed all local computations successfully, but the external AI provider could not complete the language-generation portion of this request."
        return "Orion could not complete the provider-backed language-generation portion of this request because the external AI provider is unavailable."

    def _optional_string(self, value: object) -> str | None:
        """Return a string value only when metadata is present."""
        return str(value) if value else None
