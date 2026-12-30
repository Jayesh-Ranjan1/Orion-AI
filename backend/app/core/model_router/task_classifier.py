"""Purpose: classify tasks and capabilities for Smart Model Router decisions."""

import re

from app.core.hybrid_reasoning.models import DecomposedTask, TaskExecutionType
from app.core.model_router.models import Capability, TaskType
from app.core.reasoning.intent import ReasoningIntent


class TaskClassifier:
    """Deterministically classify decomposed tasks without using an LLM."""

    _task_keywords: tuple[tuple[TaskType, tuple[str, ...]], ...] = (
        (TaskType.SUMMARIZATION, ("summarize", "summarise", "summary", "tl;dr")),
        (TaskType.DEBUGGING, ("debug", "fix this error", "traceback", "stack trace", "bug")),
        (TaskType.CODING, ("code", "function", "class", "api", "typescript", "python", "react", "fastapi")),
        (TaskType.IMAGE_GENERATION, ("generate an image", "create an image", "draw", "make an image")),
        (TaskType.IMAGE_UNDERSTANDING, ("analyze this image", "what is in this image", "describe this image")),
        (TaskType.DOCUMENT_ANALYSIS, ("document", "pdf", "docx", "slides", "presentation")),
        (TaskType.RESEARCH, ("research", "latest", "current", "news", "compare sources")),
        (TaskType.DATA_ANALYSIS, ("dataset", "csv", "spreadsheet", "analyze data", "chart")),
        (TaskType.CREATIVE_WRITING, ("write a poem", "story", "creative", "draft", "blog")),
        (TaskType.STRUCTURED_GENERATION, ("json", "schema", "table", "checklist", "outline")),
        (TaskType.REASONING, ("explain", "why", "reason", "plan", "strategy")),
        (TaskType.GENERAL_KNOWLEDGE, ("what is", "who is", "define", "describe")),
    )

    _capabilities_by_task: dict[TaskType, tuple[Capability, ...]] = {
        TaskType.ARITHMETIC: (Capability.LOCAL_DETERMINISTIC,),
        TaskType.SCIENTIFIC_CALCULATION: (Capability.LOCAL_DETERMINISTIC,),
        TaskType.ALGEBRA: (Capability.LOCAL_DETERMINISTIC,),
        TaskType.LINEAR_ALGEBRA: (Capability.LOCAL_DETERMINISTIC,),
        TaskType.GENERAL_KNOWLEDGE: (Capability.TEXT_GENERATION, Capability.REASONING),
        TaskType.REASONING: (Capability.TEXT_GENERATION, Capability.REASONING),
        TaskType.CODING: (Capability.TEXT_GENERATION, Capability.CODE_GENERATION),
        TaskType.DEBUGGING: (Capability.TEXT_GENERATION, Capability.CODE_GENERATION, Capability.REASONING),
        TaskType.CREATIVE_WRITING: (Capability.TEXT_GENERATION,),
        TaskType.SUMMARIZATION: (Capability.TEXT_GENERATION, Capability.SUMMARIZATION),
        TaskType.DOCUMENT_ANALYSIS: (Capability.TEXT_GENERATION, Capability.LONG_CONTEXT),
        TaskType.IMAGE_GENERATION: (Capability.IMAGE_GENERATION,),
        TaskType.IMAGE_UNDERSTANDING: (Capability.TEXT_GENERATION, Capability.VISION),
        TaskType.RESEARCH: (Capability.TEXT_GENERATION, Capability.CURRENT_INFORMATION),
        TaskType.DATA_ANALYSIS: (Capability.TEXT_GENERATION, Capability.REASONING, Capability.STRUCTURED_OUTPUT),
        TaskType.STRUCTURED_GENERATION: (Capability.TEXT_GENERATION, Capability.STRUCTURED_OUTPUT),
        TaskType.TOOL_EXECUTION: (Capability.TOOL_CALLING,),
        TaskType.UNKNOWN: (Capability.TEXT_GENERATION,),
    }

    def classify(self, task: DecomposedTask) -> TaskType:
        """Return a task type for a decomposed task."""
        if task.execution_type is TaskExecutionType.LOCAL:
            return self._local_task_type(task)

        text = task.prompt.lower().strip()
        for task_type, keywords in self._task_keywords:
            if any(re.search(r"\b" + re.escape(keyword) + r"\b", text) for keyword in keywords):
                return task_type
        return TaskType.UNKNOWN

    def required_capabilities(self, task_type: TaskType) -> list[Capability]:
        """Return required capabilities for the classified task type."""
        return list(self._capabilities_by_task.get(task_type, self._capabilities_by_task[TaskType.UNKNOWN]))

    def complexity(self, task: DecomposedTask) -> int:
        """Return a simple deterministic complexity score from 1 to 100."""
        text = task.prompt
        score = min(100, max(10, len(text) // 3))
        if re.search(r"\b(debug|architecture|optimize|research|compare|analyze)\b", text, re.IGNORECASE):
            score += 20
        if task.depends_on:
            score += 10
        return min(score, 100)

    def _local_task_type(self, task: DecomposedTask) -> TaskType:
        """Map CRE intent metadata to model-router task types."""
        intent = str(task.metadata.get("intent", "")).lower()
        operation = task.operation.lower()
        if intent == ReasoningIntent.SCIENTIFIC.value:
            return TaskType.SCIENTIFIC_CALCULATION
        if intent == ReasoningIntent.ALGEBRA.value or operation in {"solve_linear", "expand", "factor", "simplify"}:
            return TaskType.ALGEBRA
        if intent == ReasoningIntent.LINEAR_ALGEBRA.value or operation in {"determinant", "inverse", "transpose", "rank"}:
            return TaskType.LINEAR_ALGEBRA
        return TaskType.ARITHMETIC
