"""Purpose: build minimal provider prompts for unresolved HRE subtasks."""

from app.core.hybrid_reasoning.models import DecomposedTask, TaskExecutionRecord


class MinimalPromptBuilder:
    """Construct compact LLM prompts using only necessary local context."""

    def build(self, task: DecomposedTask, prior_records: list[TaskExecutionRecord], original_prompt: str) -> str:
        """Return the minimum prompt needed for a language task."""
        dependency_outputs = [record for record in prior_records if record.task.id in task.depends_on]
        if dependency_outputs:
            context = "; ".join(
                f"{record.task.operation} was computed locally as {record.output}" for record in dependency_outputs
            )
            return f"{context}. {task.prompt}. Keep the answer concise and beginner-friendly."
        return task.prompt or original_prompt

    def build_recovery_prompt(self, task: DecomposedTask, reason: str, original_prompt: str) -> str:
        """Return a minimal prompt for provider fallback after local failure."""
        return f"A local deterministic task failed: {task.operation}. Reason: {reason}. Complete this request: {original_prompt}"
