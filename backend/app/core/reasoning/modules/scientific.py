"""Purpose: provide deterministic scientific reasoning using Python's math library."""

import math
from time import perf_counter
from typing import Any

from app.core.reasoning.exceptions import UnsupportedOperation
from app.core.reasoning.interfaces import ReasoningModule
from app.core.reasoning.intent import ReasoningIntent
from app.core.reasoning.result import ReasoningResult
from app.core.reasoning.task import ReasoningTask

Number = int | float


class ScientificModule(ReasoningModule):
    """Execute local scientific functions without AI or provider calls."""

    _supported = {
        "sin",
        "cos",
        "tan",
        "asin",
        "acos",
        "atan",
        "sinh",
        "cosh",
        "tanh",
        "log",
        "log10",
        "ln",
        "exp",
        "constant",
        "constant_power",
        "degrees_to_radians",
        "radians_to_degrees",
    }

    def name(self) -> str:
        """Return the stable module name used by the registry and logs."""
        return "ScientificModule"

    def supported_operations(self) -> set[str]:
        """Return scientific operations supported locally."""
        return set(self._supported)

    def can_handle(self, task: ReasoningTask) -> bool:
        """Return whether this task is executable by the scientific module."""
        return task.intent == ReasoningIntent.SCIENTIFIC.value and task.operation in self.supported_operations()

    def execute(self, task: ReasoningTask) -> ReasoningResult:
        """Execute scientific reasoning and return a structured result."""
        started_at = perf_counter()
        if not self.can_handle(task):
            raise UnsupportedOperation("ScientificModule cannot handle this task.")

        try:
            value = self._execute_operation(task.operation or "", task.parameters)
        except (ValueError, OverflowError) as exc:
            raise UnsupportedOperation("Invalid scientific operation.") from exc

        duration_ms = int((perf_counter() - started_at) * 1000)
        return ReasoningResult(
            success=True,
            module=self.name(),
            answer=self._format_number(value),
            steps=[f"Operation: {task.operation}", "Executed locally with ScientificModule."],
            confidence=0.98,
            processing_time_ms=duration_ms,
            requires_llm=False,
            metadata={
                "operation": task.operation,
                "execution": "local",
                "reasoning_type": "Scientific",
            },
        )

    def health(self) -> dict[str, str]:
        """Return lightweight operational health metadata."""
        return {"status": "ready", "module": self.name()}

    def metadata(self) -> dict[str, object]:
        """Return descriptive module metadata for tooling and dashboards."""
        return {
            "name": self.name(),
            "intent": ReasoningIntent.SCIENTIFIC.value,
            "supported_operations": sorted(self.supported_operations()),
            "version": "0.9.0",
        }

    def _execute_operation(self, operation: str, parameters: dict[str, Any]) -> Number:
        """Dispatch a parsed scientific task to a safe math-library operation."""
        if operation == "constant":
            return self._constant(str(parameters["name"]))
        if operation == "constant_power":
            return self._constant(str(parameters["name"])) ** self._number(parameters["exponent"])
        if operation == "degrees_to_radians":
            return math.radians(self._number(parameters["value"]))
        if operation == "radians_to_degrees":
            return math.degrees(self._number(parameters["value"]))
        if operation in {"sin", "cos", "tan"}:
            value = self._angle_value(parameters)
            return getattr(math, operation)(value)
        if operation in {"asin", "acos", "atan", "sinh", "cosh", "tanh"}:
            return getattr(math, operation)(self._number(parameters["value"]))
        if operation in {"log", "log10"}:
            return math.log10(self._number(parameters["value"]))
        if operation == "ln":
            return math.log(self._number(parameters["value"]))
        if operation == "exp":
            return math.exp(self._number(parameters["value"]))
        raise UnsupportedOperation("Scientific operation is not supported.")

    def _angle_value(self, parameters: dict[str, Any]) -> float:
        """Return an angle in radians, converting degrees when requested."""
        value = self._number(parameters["value"])
        if parameters.get("angle_unit") == "degree":
            return math.radians(value)
        return float(value)

    def _constant(self, name: str) -> float:
        """Return a supported scientific constant."""
        constants = {"pi": math.pi, "e": math.e}
        if name not in constants:
            raise ValueError("Unsupported constant.")
        return constants[name]

    def _number(self, value: Any) -> Number:
        """Convert a parsed parameter to a number."""
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("Expected a numeric parameter.")
        return value

    def _format_number(self, value: Number) -> str:
        """Format scientific numbers for stable API responses."""
        if isinstance(value, float) and abs(value) < 1e-12:
            value = 0.0
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return f"{value:.12g}" if isinstance(value, float) else str(value)
