"""Purpose: provide deterministic symbolic algebra reasoning through SymPy."""

import re
from time import perf_counter
from typing import Any

import sympy as sp
from sympy.parsing.sympy_parser import parse_expr, standard_transformations, implicit_multiplication_application

from app.core.reasoning.exceptions import UnsupportedOperation
from app.core.reasoning.interfaces import ReasoningModule
from app.core.reasoning.intent import ReasoningIntent
from app.core.reasoning.result import ReasoningResult
from app.core.reasoning.task import ReasoningTask


class AlgebraModule(ReasoningModule):
    """Execute symbolic algebra locally using deterministic SymPy operations."""

    _supported = {"solve_linear", "simplify", "expand", "factor", "substitute", "collect"}
    _transformations = standard_transformations + (implicit_multiplication_application,)

    def name(self) -> str:
        """Return the stable module name used by the registry and logs."""
        return "AlgebraModule"

    def supported_operations(self) -> set[str]:
        """Return symbolic algebra operations supported locally."""
        return set(self._supported)

    def can_handle(self, task: ReasoningTask) -> bool:
        """Return whether this task is executable by the algebra module."""
        return task.intent == ReasoningIntent.ALGEBRA.value and task.operation in self.supported_operations()

    def execute(self, task: ReasoningTask) -> ReasoningResult:
        """Execute symbolic algebra and return a structured result."""
        started_at = perf_counter()
        if not self.can_handle(task):
            raise UnsupportedOperation("AlgebraModule cannot handle this task.")

        try:
            answer, steps = self._execute_operation(task.operation or "", task.parameters)
        except (TypeError, ValueError, sp.SympifyError, NotImplementedError) as exc:
            raise UnsupportedOperation("Invalid symbolic algebra request.") from exc

        return ReasoningResult(
            success=True,
            module=self.name(),
            answer=answer,
            steps=steps,
            confidence=0.96,
            processing_time_ms=int((perf_counter() - started_at) * 1000),
            requires_llm=False,
            metadata={
                "operation": task.operation,
                "execution": "local",
                "reasoning_type": "Symbolic Algebra",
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
            "intent": ReasoningIntent.ALGEBRA.value,
            "supported_operations": sorted(self.supported_operations()),
            "local_library_used": "SymPy",
            "version": "0.9.0",
        }

    def _execute_operation(self, operation: str, parameters: dict[str, Any]) -> tuple[str, list[str]]:
        """Dispatch parsed algebra tasks to SymPy operations."""
        if operation == "solve_linear":
            return self._solve_linear(str(parameters["equation"]))
        if operation == "simplify":
            expression = self._parse_expression(str(parameters["expression"]))
            return self._format(sp.simplify(expression)), ["Recognized expression.", "Simplified expression with SymPy."]
        if operation == "expand":
            expression = self._parse_expression(str(parameters["expression"]))
            return self._format(sp.expand(expression)), ["Recognized expression.", "Expanded expression with SymPy."]
        if operation == "factor":
            expression = self._parse_expression(str(parameters["expression"]))
            return self._format(sp.factor(expression)), ["Recognized expression.", "Factored expression with SymPy."]
        if operation == "collect":
            expression = self._parse_expression(str(parameters["expression"]))
            symbol = self._primary_symbol(expression)
            return self._format(sp.collect(expression, symbol)), ["Recognized expression.", f"Collected like terms by {symbol}."]
        if operation == "substitute":
            expression = self._parse_expression(str(parameters["expression"]))
            variable = sp.Symbol(str(parameters["variable"]))
            value = self._parse_expression(str(parameters["value"]))
            return self._format(expression.subs(variable, value)), ["Recognized expression.", f"Substituted {variable} = {value}."]
        raise UnsupportedOperation("Algebra operation is not supported.")

    def _solve_linear(self, equation_text: str) -> tuple[str, list[str]]:
        """Solve a symbolic equation and format the solution."""
        if "=" not in equation_text:
            raise ValueError("Equation must contain '='.")
        left_text, right_text = equation_text.split("=", 1)
        lhs = self._parse_expression(left_text)
        rhs = self._parse_expression(right_text)
        symbols = sorted(lhs.free_symbols | rhs.free_symbols, key=lambda symbol: symbol.name)
        if not symbols:
            raise ValueError("Equation must contain a variable.")
        symbol = symbols[0]
        solutions = sp.solve(sp.Eq(lhs, rhs), symbol)
        if not solutions:
            raise ValueError("No solution found.")
        answer = f"{symbol} = {self._format(solutions[0])}"
        steps = [
            "Recognized equation.",
            f"Selected variable {symbol}.",
            "Solved equation locally with SymPy.",
            "Returned symbolic solution.",
        ]
        return answer, steps

    def _parse_expression(self, expression: str) -> sp.Expr:
        """Parse a validated symbolic expression using SymPy."""
        cleaned = expression.strip()
        self._validate_expression(cleaned)
        return parse_expr(cleaned, transformations=self._transformations, evaluate=True)

    def _validate_expression(self, expression: str) -> None:
        """Reject unsafe symbolic syntax before handing text to SymPy."""
        if "__" in expression or not re.fullmatch(r"[a-zA-Z0-9_+\-*/().,\s]+", expression):
            raise ValueError("Expression contains unsupported characters.")
        names = set(re.findall(r"[a-zA-Z_]+", expression))
        if any(len(name) > 1 for name in names):
            raise ValueError("Only single-letter symbolic variables are supported in Phase 9.3.")

    def _primary_symbol(self, expression: sp.Expr) -> sp.Symbol:
        """Return a deterministic primary symbol for collect-like operations."""
        symbols = sorted(expression.free_symbols, key=lambda symbol: symbol.name)
        if not symbols:
            raise ValueError("Expression must contain a symbolic variable.")
        return symbols[0]

    def _format(self, value: sp.Expr) -> str:
        """Format SymPy values consistently for API responses."""
        return str(value)
