"""Purpose: provide a production-ready local arithmetic reasoning module."""

import ast
import math
import operator
from collections.abc import Callable
from time import perf_counter
from typing import Any

from app.core.reasoning.exceptions import UnsupportedOperation
from app.core.reasoning.interfaces import ReasoningModule
from app.core.reasoning.intent import ReasoningIntent
from app.core.reasoning.result import ReasoningResult
from app.core.reasoning.task import ReasoningTask

Number = int | float


class ArithmeticModule(ReasoningModule):
    """Execute deterministic arithmetic locally without eval or providers."""

    _binary_operators: dict[type[ast.operator], Callable[[float, float], float]] = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.Mod: operator.mod,
        ast.Pow: operator.pow,
    }
    _unary_operators: dict[type[ast.unaryop], Callable[[float], float]] = {
        ast.UAdd: operator.pos,
        ast.USub: operator.neg,
    }
    _supported = {
        "+",
        "-",
        "*",
        "/",
        "%",
        "**",
        "sqrt",
        "cbrt",
        "square",
        "cube",
        "factorial",
        "percentage_of",
        "abs",
        "average",
        "prime",
        "gcd",
        "lcm",
        "half",
        "multiple",
    }

    def name(self) -> str:
        """Return the stable module name used by the registry and logs."""
        return "ArithmeticModule"

    def supported_operations(self) -> set[str]:
        """Return arithmetic operations supported locally."""
        return set(self._supported)

    def can_handle(self, task: ReasoningTask) -> bool:
        """Return whether this task is executable by the arithmetic module."""
        has_expression = isinstance(task.parameters.get("expression"), str)
        return task.intent == ReasoningIntent.ARITHMETIC.value and (
            task.operation in self.supported_operations() or has_expression
        )

    def execute(self, task: ReasoningTask) -> ReasoningResult:
        """Execute arithmetic and return a structured result."""
        started_at = perf_counter()
        if not self.can_handle(task):
            raise UnsupportedOperation("ArithmeticModule cannot handle this task.")

        try:
            value = self._execute_operation(task)
        except ZeroDivisionError as exc:
            raise UnsupportedOperation("Division by zero is not supported.") from exc
        except OverflowError as exc:
            raise UnsupportedOperation("Arithmetic result is too large to compute safely.") from exc
        except (SyntaxError, TypeError, ValueError) as exc:
            raise UnsupportedOperation("Invalid arithmetic expression.") from exc

        duration_ms = int((perf_counter() - started_at) * 1000)
        operation = task.operation or "expression"
        return ReasoningResult(
            success=True,
            module=self.name(),
            answer=self._format_answer(value),
            steps=[f"Operation: {operation}", "Executed locally with ArithmeticModule."],
            confidence=0.99,
            processing_time_ms=duration_ms,
            requires_llm=False,
            metadata={
                "operation": operation,
                "execution": "local",
                "reasoning_type": "Arithmetic",
            },
        )

    def health(self) -> dict[str, str]:
        """Return lightweight operational health metadata."""
        return {"status": "ready", "module": self.name()}

    def metadata(self) -> dict[str, object]:
        """Return descriptive module metadata for tooling and dashboards."""
        return {
            "name": self.name(),
            "intent": ReasoningIntent.ARITHMETIC.value,
            "supported_operations": sorted(self.supported_operations()),
            "version": "0.9.0",
        }

    def _execute_operation(self, task: ReasoningTask) -> Number | bool:
        """Dispatch a parsed arithmetic task to the correct local operation."""
        operation = task.operation
        parameters = task.parameters

        if isinstance(parameters.get("expression"), str):
            return self._evaluate_expression(parameters["expression"])
        if operation == "sqrt":
            return self._sqrt(self._number(parameters["value"]))
        if operation == "cbrt":
            return self._cbrt(self._number(parameters["value"]))
        if operation == "square":
            value = self._number(parameters["value"])
            return value * value
        if operation == "cube":
            value = self._number(parameters["value"])
            return value * value * value
        if operation == "half":
            return self._number(parameters["value"]) / 2
        if operation == "percentage_of":
            return self._number(parameters["percent"]) / 100 * self._number(parameters["value"])
        if operation == "factorial":
            return self._factorial(self._integer(parameters["value"]))
        if operation == "abs":
            return abs(self._number(parameters["value"]))
        if operation == "average":
            values = [self._number(value) for value in parameters["values"]]
            if not values:
                raise ValueError("Average requires at least one value.")
            return sum(values) / len(values)
        if operation == "prime":
            return self._is_prime(self._integer(parameters["value"]))
        if operation == "gcd":
            values = [self._integer(value) for value in parameters["values"]]
            return math.gcd(*values)
        if operation == "lcm":
            values = [self._integer(value) for value in parameters["values"]]
            return math.lcm(*values)
        if operation == "multiple":
            return self._number(parameters["base"]) * self._integer(parameters["ordinal"])

        raise UnsupportedOperation("Arithmetic operation is not supported.")

    def _evaluate_expression(self, expression: str) -> float:
        """Safely evaluate an arithmetic expression using Python's AST."""
        tree = ast.parse(expression, mode="eval")
        return self._evaluate_node(tree.body)

    def _evaluate_node(self, node: ast.AST) -> float:
        """Evaluate only safe numeric, unary, binary, and whitelisted call nodes."""
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return float(node.value)
        if isinstance(node, ast.UnaryOp):
            operator_function = self._unary_operators.get(type(node.op))
            if operator_function is None:
                raise UnsupportedOperation("Unary operation is not supported.")
            return operator_function(self._evaluate_node(node.operand))
        if isinstance(node, ast.BinOp):
            operator_function = self._binary_operators.get(type(node.op))
            if operator_function is None:
                raise UnsupportedOperation("Arithmetic operation is not supported.")
            left = self._evaluate_node(node.left)
            right = self._evaluate_node(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 1000:
                raise UnsupportedOperation("Exponent is too large to compute safely.")
            return operator_function(left, right)
        if isinstance(node, ast.Call):
            return self._evaluate_call(node)
        raise UnsupportedOperation("Expression contains unsupported syntax.")

    def _evaluate_call(self, node: ast.Call) -> float:
        """Evaluate whitelisted arithmetic function calls."""
        if not isinstance(node.func, ast.Name):
            raise UnsupportedOperation("Only direct arithmetic functions are supported.")
        arguments = [self._evaluate_node(argument) for argument in node.args]
        if node.keywords:
            raise UnsupportedOperation("Keyword arguments are not supported.")

        functions: dict[str, Callable[..., Number]] = {
            "sqrt": self._sqrt,
            "cbrt": self._cbrt,
            "abs": abs,
            "factorial": lambda value: self._factorial(self._integer(value)),
            "gcd": lambda *values: math.gcd(*[self._integer(value) for value in values]),
            "lcm": lambda *values: math.lcm(*[self._integer(value) for value in values]),
            "average": lambda *values: sum(values) / len(values),
        }
        function = functions.get(node.func.id)
        if function is None:
            raise UnsupportedOperation("Arithmetic function is not supported.")
        if node.func.id == "average" and not arguments:
            raise ValueError("Average requires at least one value.")
        return float(function(*arguments))

    def _sqrt(self, value: Number) -> float:
        """Return the square root of a non-negative number."""
        if value < 0:
            raise ValueError("Cannot take square root of a negative number.")
        return math.sqrt(value)

    def _cbrt(self, value: Number) -> float:
        """Return the real cube root of a number."""
        return math.copysign(abs(value) ** (1 / 3), value)

    def _factorial(self, value: int) -> int:
        """Return factorial for a safe non-negative integer."""
        if value < 0 or value > 1000:
            raise ValueError("Factorial input must be between 0 and 1000.")
        return math.factorial(value)

    def _is_prime(self, value: int) -> bool:
        """Return whether an integer is prime."""
        if value < 2:
            return False
        if value == 2:
            return True
        if value % 2 == 0:
            return False
        limit = int(math.sqrt(value)) + 1
        for divisor in range(3, limit, 2):
            if value % divisor == 0:
                return False
        return True

    def _integer(self, value: Any) -> int:
        """Convert a value to an integer only when it is mathematically integral."""
        numeric = self._number(value)
        if not float(numeric).is_integer():
            raise ValueError("Operation requires an integer.")
        return int(numeric)

    def _number(self, value: Any) -> Number:
        """Convert a parsed parameter to a number."""
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("Expected a numeric parameter.")
        return value

    def _format_answer(self, value: Number | bool) -> str:
        """Format numeric and boolean results for API responses."""
        if isinstance(value, bool):
            return "Yes" if value else "No"
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return f"{value:.12g}" if isinstance(value, float) else str(value)
