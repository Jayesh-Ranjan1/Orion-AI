"""Purpose: deterministically classify reasoning intents without AI."""

from enum import StrEnum
import re


class ReasoningIntent(StrEnum):
    """Supported high-level reasoning intents for CRE routing."""

    ARITHMETIC = "arithmetic"
    SCIENTIFIC = "scientific"
    ALGEBRA = "algebra"
    LINEAR_ALGEBRA = "linear_algebra"
    STATISTICS = "statistics"
    GEOMETRY = "geometry"
    CALCULUS = "calculus"
    UNKNOWN = "unknown"


class IntentAnalyzer:
    """Lightweight deterministic analyzer for reasoning prompts."""

    _number = r"-?\d+(?:\.\d+)?(?:e[+\-]?\d+)?"
    _arithmetic_expression = re.compile(rf"{_number}\s*(?:\*\*|[+\-*/%^])\s*{_number}")
    _algebraic_expression = re.compile(r"\b[a-z]\b|\d+[a-z]|[a-z]\s*(?:\*\*|\^)")
    _arithmetic_terms = {
        "add",
        "addition",
        "sum",
        "plus",
        "subtract",
        "subtraction",
        "minus",
        "multiply",
        "multiplied",
        "times",
        "divide",
        "divided",
        "quotient",
        "multiple",
        "multiples",
        "modulo",
        "mod",
        "remainder",
        "power",
        "squared",
        "cubed",
        "cube of",
        "square root",
        "cube root",
        "sqrt",
        "root",
        "factorial",
        "percent",
        "percentage",
        "half of",
        "absolute value",
        "average",
        "prime",
        "gcd",
        "greatest common divisor",
        "lcm",
        "least common multiple",
    }
    _scientific_terms = {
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
        "pi",
        "radian",
        "degree",
        "e squared",
    }
    _linear_algebra_terms = {
        "matrix",
        "matrices",
        "determinant",
        "transpose",
        "inverse",
        "rank",
        "identity matrix",
        "zero matrix",
        "dot product",
        "cross product",
        "scalar multiplication",
    }
    _calculus_terms = {"differentiate", "derivative", "integrate", "integral", "limit"}
    _statistics_terms = {"mean", "median", "mode", "variance", "standard deviation", "probability"}
    _geometry_terms = {"area", "perimeter", "triangle", "circle", "radius", "diameter", "angle"}
    _algebra_terms = {
        "solve",
        "solve for",
        "equation",
        "simplify",
        "expand",
        "factor",
        "polynomial",
        "substitute",
        "collect",
        "like terms",
    }

    def analyze(self, normalized_prompt: str) -> ReasoningIntent:
        """Return the deterministic reasoning intent for a normalized prompt."""
        prompt = f" {normalized_prompt.lower()} "

        if self._contains_any(prompt, self._linear_algebra_terms):
            return ReasoningIntent.LINEAR_ALGEBRA

        if self._contains_any(prompt, self._calculus_terms):
            return ReasoningIntent.CALCULUS

        if self._contains_any(prompt, self._statistics_terms):
            return ReasoningIntent.STATISTICS

        if self._contains_any(prompt, self._geometry_terms):
            return ReasoningIntent.GEOMETRY

        arithmetic_match = self._arithmetic_expression.search(prompt)
        has_symbolic_variable = bool(self._algebraic_expression.search(prompt))
        if arithmetic_match and not has_symbolic_variable:
            return ReasoningIntent.ARITHMETIC

        if self._contains_any(prompt, self._algebra_terms) or ("=" in prompt and has_symbolic_variable):
            return ReasoningIntent.ALGEBRA

        if self._contains_any(prompt, self._scientific_terms):
            return ReasoningIntent.SCIENTIFIC

        if arithmetic_match or self._contains_any(prompt, self._arithmetic_terms):
            return ReasoningIntent.ARITHMETIC

        return ReasoningIntent.UNKNOWN

    def _contains_any(self, prompt: str, terms: set[str]) -> bool:
        """Return whether a normalized prompt contains any full term."""
        for term in terms:
            if " " in term:
                if term in prompt:
                    return True
                continue
            if re.search(rf"\b{re.escape(term)}\b", prompt):
                return True
        return False

