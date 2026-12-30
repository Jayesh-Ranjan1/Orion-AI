"""Purpose: provide deterministic linear algebra reasoning through SymPy."""

from time import perf_counter
from typing import Any

import sympy as sp

from app.core.reasoning.exceptions import UnsupportedOperation
from app.core.reasoning.interfaces import ReasoningModule
from app.core.reasoning.intent import ReasoningIntent
from app.core.reasoning.result import ReasoningResult
from app.core.reasoning.task import ReasoningTask


class LinearAlgebraModule(ReasoningModule):
    """Execute matrix and vector operations locally using SymPy."""

    _supported = {
        "matrix",
        "matrix_add",
        "matrix_subtract",
        "matrix_multiply",
        "scalar_multiply",
        "transpose",
        "determinant",
        "inverse",
        "rank",
        "identity_matrix",
        "zero_matrix",
        "dot_product",
        "cross_product",
    }

    def name(self) -> str:
        """Return the stable module name used by the registry and logs."""
        return "LinearAlgebraModule"

    def supported_operations(self) -> set[str]:
        """Return linear algebra operations supported locally."""
        return set(self._supported)

    def can_handle(self, task: ReasoningTask) -> bool:
        """Return whether this task is executable by the linear algebra module."""
        return task.intent == ReasoningIntent.LINEAR_ALGEBRA.value and task.operation in self.supported_operations()

    def execute(self, task: ReasoningTask) -> ReasoningResult:
        """Execute linear algebra and return a structured result."""
        started_at = perf_counter()
        if not self.can_handle(task):
            raise UnsupportedOperation("LinearAlgebraModule cannot handle this task.")

        try:
            value, steps = self._execute_operation(task.operation or "", task.parameters)
        except (TypeError, ValueError, sp.NonInvertibleMatrixError, ShapeError) as exc:
            raise UnsupportedOperation("Invalid linear algebra request.") from exc

        return ReasoningResult(
            success=True,
            module=self.name(),
            answer=self._format(value),
            steps=steps,
            confidence=0.96,
            processing_time_ms=int((perf_counter() - started_at) * 1000),
            requires_llm=False,
            metadata={
                "operation": task.operation,
                "execution": "local",
                "reasoning_type": "Linear Algebra",
                "local_library_used": "SymPy",
            },
        )

    def health(self) -> dict[str, str]:
        """Return lightweight operational health metadata."""
        return {"status": "ready", "module": self.name(), "library": "SymPy"}

    def metadata(self) -> dict[str, object]:
        """Return descriptive module metadata for tooling and dashboards."""
        return {
            "name": self.name(),
            "intent": ReasoningIntent.LINEAR_ALGEBRA.value,
            "supported_operations": sorted(self.supported_operations()),
            "local_library_used": "SymPy",
            "version": "0.9.0",
        }

    def _execute_operation(self, operation: str, parameters: dict[str, Any]) -> tuple[Any, list[str]]:
        """Dispatch parsed linear algebra tasks to SymPy operations."""
        if operation == "matrix":
            return self._matrix(parameters["matrix"]), ["Recognized matrix literal."]
        if operation == "matrix_add":
            return self._matrix(parameters["left"]) + self._matrix(parameters["right"]), ["Recognized two matrices.", "Added matrices locally."]
        if operation == "matrix_subtract":
            return self._matrix(parameters["left"]) - self._matrix(parameters["right"]), ["Recognized two matrices.", "Subtracted matrices locally."]
        if operation == "matrix_multiply":
            return self._matrix(parameters["left"]) * self._matrix(parameters["right"]), ["Recognized two matrices.", "Multiplied matrices locally."]
        if operation == "scalar_multiply":
            return parameters["scalar"] * self._matrix(parameters["matrix"]), ["Recognized scalar and matrix.", "Applied scalar multiplication locally."]
        if operation == "transpose":
            return self._matrix(parameters["matrix"]).T, ["Recognized matrix.", "Computed transpose locally."]
        if operation == "determinant":
            return self._matrix(parameters["matrix"]).det(), ["Recognized square matrix.", "Computed determinant locally."]
        if operation == "inverse":
            return self._matrix(parameters["matrix"]).inv(), ["Recognized square matrix.", "Computed inverse locally."]
        if operation == "rank":
            return self._matrix(parameters["matrix"]).rank(), ["Recognized matrix.", "Computed rank locally."]
        if operation == "identity_matrix":
            return sp.eye(int(parameters["size"])), ["Recognized identity matrix size.", "Created identity matrix locally."]
        if operation == "zero_matrix":
            return sp.zeros(int(parameters["rows"]), int(parameters["columns"])), ["Recognized zero matrix dimensions.", "Created zero matrix locally."]
        if operation == "dot_product":
            return self._vector(parameters["left"]).dot(self._vector(parameters["right"])), ["Recognized two vectors.", "Computed dot product locally."]
        if operation == "cross_product":
            return self._vector(parameters["left"]).cross(self._vector(parameters["right"])), ["Recognized two 3D vectors.", "Computed cross product locally."]
        raise UnsupportedOperation("Linear algebra operation is not supported.")

    def _matrix(self, value: Any) -> sp.Matrix:
        """Convert a parsed matrix literal to a SymPy matrix."""
        matrix = sp.Matrix(value)
        if matrix.rows == 0 or matrix.cols == 0:
            raise ValueError("Matrix cannot be empty.")
        return matrix

    def _vector(self, value: Any) -> sp.Matrix:
        """Convert a parsed vector literal to a SymPy column vector."""
        vector = sp.Matrix(value)
        if vector.cols != 1:
            vector = sp.Matrix(list(value))
        return vector

    def _format(self, value: Any) -> str:
        """Format SymPy matrix, vector, and scalar results for API responses."""
        if isinstance(value, sp.MatrixBase):
            return str(value.tolist())
        return str(value)


ShapeError = sp.matrices.exceptions.ShapeError
