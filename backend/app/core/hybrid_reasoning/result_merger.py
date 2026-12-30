"""Purpose: merge HRE task outputs into one coherent response."""

from app.core.hybrid_reasoning.models import TaskExecutionRecord


class ResultMerger:
    """Combine local and provider outputs into a single Orion response."""

    def merge(self, records: list[TaskExecutionRecord]) -> str:
        """Return a seamless response from ordered execution records."""
        if not records:
            return ""
        if len(records) == 1:
            return records[0].output

        sections: list[str] = []
        for record in records:
            label = self._label_for(record)
            sections.append(f"{label}:\n{record.output}")
        return "\n\n".join(sections)

    def _label_for(self, record: TaskExecutionRecord) -> str:
        """Return a human-friendly section label for a task record."""
        labels = {
            "determinant": "Determinant",
            "matrix_multiply": "Matrix Multiplication",
            "solve_linear": "Solution",
            "explanation": "Explanation",
            "summary": "Summary",
            "generation": "Response",
        }
        return labels.get(record.task.operation, record.task.operation.replace("_", " ").title())
