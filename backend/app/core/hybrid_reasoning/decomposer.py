"""Purpose: split user prompts into ordered executable subtasks."""

import re

from app.core.reasoning.intent import ReasoningIntent
from app.core.reasoning.parser import TaskParser
from app.core.hybrid_reasoning.models import DecomposedTask, TaskExecutionType


class TaskDecomposer:
    """Create ordered HRE subtasks from a user prompt."""

    _llm_markers = {
        "explain": "explanation",
        "summarize": "summary",
        "summary": "summary",
        "write": "generation",
        "poem": "generation",
        "latest": "current_information",
        "news": "current_information",
        "significance": "explanation",
        "why": "explanation",
    }
    _local_intents = {
        ReasoningIntent.ARITHMETIC.value,
        ReasoningIntent.SCIENTIFIC.value,
        ReasoningIntent.ALGEBRA.value,
        ReasoningIntent.LINEAR_ALGEBRA.value,
    }

    def __init__(self, task_parser: TaskParser | None = None) -> None:
        """Create a decomposer with an injectable CRE task parser."""
        self._task_parser = task_parser or TaskParser()

    def decompose(self, prompt: str) -> list[DecomposedTask]:
        """Return ordered executable subtasks for a prompt."""
        local_task = self._local_task(prompt)
        llm_tasks = self._llm_tasks(prompt, local_task.id if local_task else None)

        if local_task and llm_tasks:
            return [local_task, *llm_tasks]
        if local_task:
            return [local_task]
        if llm_tasks:
            return llm_tasks
        return []

    def _local_task(self, prompt: str) -> DecomposedTask | None:
        """Return the first local CRE task detected in the prompt."""
        candidates: list[str] = []
        for delimiter in (" and ", " then ", ";"):
            if delimiter in prompt.lower():
                candidates.extend(part.strip() for part in re.split(delimiter, prompt, maxsplit=1, flags=re.IGNORECASE) if part.strip())
        candidates.append(prompt)

        for candidate in candidates:
            task = self._task_parser.parse(candidate)
            if task.intent in self._local_intents and task.operation is not None:
                return DecomposedTask(
                    prompt=candidate,
                    operation=str(task.operation),
                    execution_type=TaskExecutionType.LOCAL,
                    metadata={"intent": task.intent},
                )
        return None

    def _llm_tasks(self, prompt: str, dependency_id: str | None) -> list[DecomposedTask]:
        """Return language-generation tasks detected in a prompt."""
        lowered = prompt.lower()
        tasks: list[DecomposedTask] = []
        seen_operations: set[str] = set()
        for marker, operation in self._llm_markers.items():
            if marker in lowered and operation not in seen_operations:
                tasks.append(
                    DecomposedTask(
                        prompt=self._extract_llm_prompt(prompt, marker),
                        operation=operation,
                        execution_type=TaskExecutionType.LLM,
                        depends_on=[dependency_id] if dependency_id else [],
                        metadata={"marker": marker},
                    )
                )
                seen_operations.add(operation)
        if not tasks and self._looks_llm_only(lowered):
            tasks.append(DecomposedTask(prompt=prompt, operation="generation", execution_type=TaskExecutionType.LLM))
        return tasks

    def _extract_llm_prompt(self, prompt: str, marker: str) -> str:
        """Return the language portion of a hybrid request when possible."""
        match = re.search(rf"\b{re.escape(marker)}\b.*", prompt, flags=re.IGNORECASE)
        return match.group(0).strip() if match else prompt

    def _looks_llm_only(self, lowered_prompt: str) -> bool:
        """Return whether a prompt clearly needs language generation or external knowledge."""
        return any(marker in lowered_prompt for marker in self._llm_markers)

