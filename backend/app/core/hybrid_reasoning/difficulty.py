"""Purpose: classify decomposed task difficulty for HRE routing."""

from app.core.hybrid_reasoning.models import DecomposedTask, DifficultyCategory, TaskExecutionType


class DifficultyAnalyzer:
    """Classify tasks into local, hybrid, or LLM-only execution categories."""

    def analyze(self, task: DecomposedTask) -> DifficultyCategory:
        """Return the difficulty category for one decomposed task."""
        if task.execution_type is TaskExecutionType.LOCAL:
            return DifficultyCategory.LOCAL_ONLY
        if task.depends_on:
            return DifficultyCategory.HYBRID
        return DifficultyCategory.LLM_ONLY
