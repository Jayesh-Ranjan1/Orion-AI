"""Purpose: determine HRE execution order from task dependencies."""

from app.core.hybrid_reasoning.models import DecomposedTask


class ExecutionPlanner:
    """Create a deterministic execution plan that respects dependencies."""

    def plan(self, tasks: list[DecomposedTask]) -> list[DecomposedTask]:
        """Return ordered tasks without duplicate execution."""
        ordered: list[DecomposedTask] = []
        visited: set[str] = set()
        task_by_id = {task.id: task for task in tasks}

        def visit(task: DecomposedTask) -> None:
            if task.id in visited:
                return
            for dependency_id in task.depends_on:
                dependency = task_by_id.get(dependency_id)
                if dependency is not None:
                    visit(dependency)
            visited.add(task.id)
            ordered.append(task)

        for task in tasks:
            visit(task)
        return ordered
