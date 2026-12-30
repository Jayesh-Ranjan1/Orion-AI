"""Purpose: evaluate simple arithmetic locally without using an LLM."""

import ast
import math
import operator
from collections.abc import Callable


Number = int | float


class CalculatorHandler:
    """Handler for safe local arithmetic expressions."""

    calls_llm = False

    _binary_operators: dict[type[ast.operator], Callable[[Number, Number], Number]] = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.Mod: operator.mod,
        ast.Pow: operator.pow,
    }
    _unary_operators: dict[type[ast.unaryop], Callable[[Number], Number]] = {
        ast.UAdd: operator.pos,
        ast.USub: operator.neg,
    }

    async def handle(self, message: str) -> str:
        """Evaluate a simple arithmetic expression safely."""
        try:
            expression = ast.parse(message, mode="eval")
            result = self._evaluate(expression.body)
        except ZeroDivisionError:
            return "Cannot divide by zero."
        except (SyntaxError, TypeError, ValueError, OverflowError):
            return "I could not calculate that expression safely."

        return self._format_result(result)

    def _evaluate(self, node: ast.AST) -> Number:
        """Evaluate only supported arithmetic AST nodes."""
        if isinstance(node, ast.Constant) and isinstance(node.value, int | float):
            return node.value

        if isinstance(node, ast.BinOp):
            return self._evaluate_binary_operation(node)

        if isinstance(node, ast.UnaryOp):
            return self._evaluate_unary_operation(node)

        if isinstance(node, ast.Call):
            return self._evaluate_call(node)

        raise ValueError("Unsupported arithmetic expression.")

    def _evaluate_binary_operation(self, node: ast.BinOp) -> Number:
        """Evaluate a supported binary operation."""
        operator_function = self._binary_operators.get(type(node.op))
        if operator_function is None:
            raise ValueError("Unsupported arithmetic operator.")

        left = self._evaluate(node.left)
        right = self._evaluate(node.right)

        return operator_function(left, right)

    def _evaluate_unary_operation(self, node: ast.UnaryOp) -> Number:
        """Evaluate a supported unary operation."""
        operator_function = self._unary_operators.get(type(node.op))
        if operator_function is None:
            raise ValueError("Unsupported unary operator.")

        return operator_function(self._evaluate(node.operand))

    def _evaluate_call(self, node: ast.Call) -> Number:
        """Evaluate supported math function calls."""
        if not isinstance(node.func, ast.Name) or node.func.id != "sqrt" or len(node.args) != 1:
            raise ValueError("Unsupported function call.")

        value = self._evaluate(node.args[0])
        if value < 0:
            raise ValueError("Cannot take square root of a negative number.")

        return math.sqrt(value)

    def _format_result(self, result: Number) -> str:
        """Format numeric results for API responses."""
        if isinstance(result, float) and result.is_integer():
            return str(int(result))

        return str(result)