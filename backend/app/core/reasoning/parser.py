"""Purpose: normalize prompts and parse them into reusable reasoning tasks."""

from ast import literal_eval
from functools import lru_cache
import re
from typing import Any

from app.core.reasoning.exceptions import NormalizationError, ParsingError
from app.core.reasoning.intent import IntentAnalyzer, ReasoningIntent
from app.core.reasoning.task import ReasoningTask


class PromptNormalizer:
    """Normalize user prompts before downstream reasoning modules inspect them."""

    _unicode_replacements = {
        "\u00d7": " * ",
        "\u2715": " * ",
        "\u00f7": " / ",
        "\u2212": " - ",
        "\u2014": " - ",
        "\u2013": " - ",
        "\u221a": " sqrt ",
        "\u03c0": " pi ",
        "\u00b2": " ** 2",
        "\u00b3": " ** 3",
    }
    _superscripts = str.maketrans("\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079", "0123456789")
    _filler_patterns = [
        r"\bwhat is\b",
        r"\bwhat's\b",
        r"\bplease\b",
        r"\bcan you\b",
        r"\bcould you\b",
        r"\bcalculate\b",
        r"\bcompute\b",
        r"\bevaluate\b",
        r"\bthe value of\b",
        r"\bhow much is\b",
    ]

    def normalize(self, prompt: str) -> str:
        """Return a deterministic normalized prompt."""
        if not isinstance(prompt, str):
            raise NormalizationError("Prompt must be text.")
        return self._normalize_cached(prompt)

    @staticmethod
    @lru_cache(maxsize=512)
    def _normalize_cached(prompt: str) -> str:
        """Normalize prompt text with a small cache for repeated deterministic work."""
        normalized = prompt.strip().lower()
        normalized = PromptNormalizer._normalize_superscript_powers(normalized)
        for source, replacement in PromptNormalizer._unicode_replacements.items():
            normalized = normalized.replace(source, replacement)

        normalized = normalized.replace("^", " ** ")
        normalized = re.sub(r"(?<=\d)\s*x\s*(?=\d)", " * ", normalized)
        normalized = re.sub(r"\bdegrees\b", "degree", normalized)
        normalized = re.sub(r"\bradians\b", "radian", normalized)
        normalized = re.sub(r"\s+", " ", normalized)

        for pattern in PromptNormalizer._filler_patterns:
            normalized = re.sub(pattern, " ", normalized)

        normalized = re.sub(r"\s+", " ", normalized).strip()
        normalized = normalized.rstrip("?.!")

        if not normalized:
            raise NormalizationError("Prompt is empty after normalization.")

        return normalized

    @staticmethod
    def _normalize_superscript_powers(text: str) -> str:
        """Convert unicode superscript runs into Python-style exponent syntax."""
        return re.sub(
            r"([a-z0-9)]+)([\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079]+)",
            lambda match: f"{match.group(1)} ** {match.group(2).translate(PromptNormalizer._superscripts)}",
            text,
        )


class TaskParser:
    """Parse normalized prompts into ReasoningTask objects."""

    _number = r"-?\d+(?:\.\d+)?(?:e[+\-]?\d+)?"
    _expression_pattern = re.compile(rf"(?P<expression>{_number}(?:\s*(?:\*\*|[+\-*/%])\s*{_number})+)")
    _operator_pattern = re.compile(r"\*\*|[+\-*/%]")
    _ordinal_values = {
        "first": 1,
        "second": 2,
        "third": 3,
        "fourth": 4,
        "fifth": 5,
        "sixth": 6,
        "seventh": 7,
        "eighth": 8,
        "ninth": 9,
        "tenth": 10,
    }

    def __init__(self, normalizer: PromptNormalizer | None = None, intent_analyzer: IntentAnalyzer | None = None) -> None:
        """Create a parser with injectable normalization and intent components."""
        self._normalizer = normalizer or PromptNormalizer()
        self._intent_analyzer = intent_analyzer or IntentAnalyzer()

    def parse(self, prompt: str) -> ReasoningTask:
        """Return a ReasoningTask parsed from a raw prompt."""
        try:
            normalized_prompt = self._normalizer.normalize(prompt)
            intent = self._intent_analyzer.analyze(normalized_prompt)
            entities, operation, parameters = self._extract_entities(normalized_prompt, intent)
        except NormalizationError:
            raise
        except Exception as exc:
            raise ParsingError("Unable to parse reasoning task.") from exc

        return ReasoningTask(
            original_prompt=prompt,
            normalized_prompt=normalized_prompt,
            intent=intent.value,
            entities=entities,
            operation=operation,
            parameters=parameters,
            metadata={"parser": self.__class__.__name__},
        )

    def _extract_entities(self, normalized_prompt: str, intent: ReasoningIntent) -> tuple[dict[str, Any], str | None, dict[str, Any]]:
        """Extract deterministic entities for supported reasoning intents."""
        if intent is ReasoningIntent.ARITHMETIC:
            return self._extract_arithmetic(normalized_prompt)
        if intent is ReasoningIntent.SCIENTIFIC:
            return self._extract_scientific(normalized_prompt)
        if intent is ReasoningIntent.ALGEBRA:
            return self._extract_algebra(normalized_prompt)
        if intent is ReasoningIntent.LINEAR_ALGEBRA:
            return self._extract_linear_algebra(normalized_prompt)
        return {}, None, {}

    def _extract_algebra(self, prompt: str) -> tuple[dict[str, Any], str | None, dict[str, Any]]:
        """Extract symbolic algebra operations from normalized text."""
        if match := re.search(r"substitute\s+([a-z])\s*=\s*([^\s]+)\s+in\s+(.+)", prompt):
            return self._task_payload("substitute", variable=match.group(1), value=match.group(2), expression=self._clean_symbolic(match.group(3)))
        if "=" in prompt:
            return self._task_payload("solve_linear", equation=self._clean_symbolic(self._strip_prefix(prompt, "solve")))
        for operation in ("expand", "factor", "simplify", "collect"):
            if prompt.startswith(operation):
                expression = self._strip_prefix(prompt, operation)
                return self._task_payload(operation, expression=self._clean_symbolic(expression))
        if "like terms" in prompt:
            expression = prompt.split("like terms", 1)[1]
            return self._task_payload("collect", expression=self._clean_symbolic(expression))
        return self._task_payload("simplify", expression=self._clean_symbolic(prompt))

    def _extract_linear_algebra(self, prompt: str) -> tuple[dict[str, Any], str | None, dict[str, Any]]:
        """Extract matrix and vector operations from normalized text."""
        matrices = self._matrix_literals(prompt)
        vectors = self._vector_literals(prompt)

        if "dot product" in prompt and len(vectors) >= 2:
            return self._task_payload("dot_product", left=vectors[0], right=vectors[1])
        if "cross product" in prompt and len(vectors) >= 2:
            return self._task_payload("cross_product", left=vectors[0], right=vectors[1])
        if "identity matrix" in prompt:
            size = self._first_integer(prompt) or 3
            return self._task_payload("identity_matrix", size=size)
        if "zero matrix" in prompt:
            numbers = [int(value) for value in re.findall(r"\d+", prompt)]
            rows = numbers[0] if numbers else 3
            columns = numbers[1] if len(numbers) > 1 else rows
            return self._task_payload("zero_matrix", rows=rows, columns=columns)
        if "transpose" in prompt and matrices:
            return self._task_payload("transpose", matrix=matrices[0])
        if "determinant" in prompt and matrices:
            return self._task_payload("determinant", matrix=matrices[0])
        if "inverse" in prompt and matrices:
            return self._task_payload("inverse", matrix=matrices[0])
        if "rank" in prompt and matrices:
            return self._task_payload("rank", matrix=matrices[0])
        if self._contains_matrix_multiply(prompt) and len(matrices) >= 2:
            return self._task_payload("matrix_multiply", left=matrices[0], right=matrices[1])
        if self._contains_matrix_add(prompt) and len(matrices) >= 2:
            return self._task_payload("matrix_add", left=matrices[0], right=matrices[1])
        if self._contains_matrix_subtract(prompt) and len(matrices) >= 2:
            return self._task_payload("matrix_subtract", left=matrices[0], right=matrices[1])
        if match := re.search(rf"scalar multiply\s+(?P<scalar>{self._number})", prompt):
            if matrices:
                return self._task_payload("scalar_multiply", scalar=self._parse_number(match.group("scalar")), matrix=matrices[0])
        if matrices:
            return self._task_payload("matrix", matrix=matrices[0])
        return {}, None, {}

    def _extract_arithmetic(self, prompt: str) -> tuple[dict[str, Any], str | None, dict[str, Any]]:
        """Extract arithmetic operations and parameters from normalized text."""
        if match := re.search(rf"(?P<ordinal>first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|\d+(?:st|nd|rd|th)?) multiple of (?P<base>{self._number})", prompt):
            return self._task_payload("multiple", base=self._parse_number(match.group("base")), ordinal=self._parse_ordinal(match.group("ordinal")))
        if match := re.search(rf"(?P<percent>{self._number})\s*(?:percent|%) of (?P<value>{self._number})", prompt):
            return self._task_payload("percentage_of", percent=self._parse_number(match.group("percent")), value=self._parse_number(match.group("value")))
        if match := re.search(rf"(?:factorial of (?P<a>{self._number})|(?P<b>{self._number}) factorial)", prompt):
            return self._task_payload("factorial", value=self._parse_number(match.group("a") or match.group("b")))
        if match := re.search(rf"(?:square root|sqrt)\s*(?:of)?\s*(?P<value>{self._number})", prompt):
            return self._task_payload("sqrt", value=self._parse_number(match.group("value")))
        if match := re.search(rf"cube root\s*(?:of)?\s*(?P<value>{self._number})", prompt):
            return self._task_payload("cbrt", value=self._parse_number(match.group("value")))
        if match := re.search(rf"(?:cube of (?P<a>{self._number})|(?P<b>{self._number}) cubed)", prompt):
            return self._task_payload("cube", value=self._parse_number(match.group("a") or match.group("b")))
        if match := re.search(rf"(?:square of (?P<a>{self._number})|(?P<b>{self._number}) squared)", prompt):
            return self._task_payload("square", value=self._parse_number(match.group("a") or match.group("b")))
        if match := re.search(rf"half of (?P<value>{self._number})", prompt):
            return self._task_payload("half", value=self._parse_number(match.group("value")))
        if match := re.search(rf"(?:absolute value|abs)\s*(?:of)?\s*(?P<value>{self._number})", prompt):
            return self._task_payload("abs", value=self._parse_number(match.group("value")))
        if "average" in prompt:
            numbers = self._numbers(prompt)
            if numbers:
                return self._task_payload("average", values=numbers)
        if "prime" in prompt:
            numbers = self._numbers(prompt)
            if numbers:
                return self._task_payload("prime", value=numbers[0])
        if "gcd" in prompt or "greatest common divisor" in prompt:
            numbers = self._numbers(prompt)
            if len(numbers) >= 2:
                return self._task_payload("gcd", values=numbers)
        if "lcm" in prompt or "least common multiple" in prompt:
            numbers = self._numbers(prompt)
            if len(numbers) >= 2:
                return self._task_payload("lcm", values=numbers)
        if match := re.search(rf"multiply (?P<left>{self._number}) by (?P<right>{self._number})", prompt):
            return self._expression_payload(f"{match.group('left')}*{match.group('right')}", "*")
        if match := re.search(rf"divide (?P<left>{self._number}) by (?P<right>{self._number})", prompt):
            return self._expression_payload(f"{match.group('left')}/{match.group('right')}", "/")
        if match := re.search(rf"add (?P<left>{self._number}) and (?P<right>{self._number})", prompt):
            return self._expression_payload(f"{match.group('left')}+{match.group('right')}", "+")
        if match := re.search(rf"subtract (?P<left>{self._number}) from (?P<right>{self._number})", prompt):
            return self._expression_payload(f"{match.group('right')}-{match.group('left')}", "-")
        natural_expression = self._natural_binary_expression(prompt)
        if natural_expression is not None:
            return natural_expression
        direct_expression = self._direct_expression(prompt)
        if direct_expression is not None:
            operator_match = self._operator_pattern.search(direct_expression)
            operation = operator_match.group(0) if operator_match else None
            return self._expression_payload(direct_expression, operation)
        match = self._expression_pattern.search(prompt)
        if match is None:
            return {}, None, {}
        expression = match.group("expression").replace(" ", "")
        operator_match = self._operator_pattern.search(expression)
        operation = operator_match.group(0) if operator_match else None
        return self._expression_payload(expression, operation)

    def _extract_scientific(self, prompt: str) -> tuple[dict[str, Any], str | None, dict[str, Any]]:
        """Extract scientific operations and parameters from normalized text."""
        if match := re.search(rf"(?P<value>{self._number}) degree to radian", prompt):
            return self._task_payload("degrees_to_radians", value=self._parse_number(match.group("value")))
        if match := re.search(rf"(?P<value>{self._number}) radian to degree", prompt):
            return self._task_payload("radians_to_degrees", value=self._parse_number(match.group("value")))
        if re.fullmatch(r"pi", prompt):
            return self._task_payload("constant", name="pi")
        if re.fullmatch(r"e", prompt):
            return self._task_payload("constant", name="e")
        if re.search(r"e squared", prompt):
            return self._task_payload("constant_power", name="e", exponent=2)
        if match := re.search(rf"(?P<function>asin|acos|atan|sinh|cosh|tanh|sin|cos|tan|log10|log|ln|exp)\s*\(?\s*(?P<value>{self._number})\s*(?P<unit>degree|radian)?\s*\)?", prompt):
            return self._task_payload(match.group("function"), value=self._parse_number(match.group("value")), angle_unit=match.group("unit") or "radian")
        return {}, None, {}

    def _matrix_literals(self, prompt: str) -> list[list[list[int | float]]]:
        """Return matrix literals from a prompt."""
        matrices: list[list[list[int | float]]] = []
        for match in re.finditer(r"\[\s*\[[^\]]+\](?:\s*,\s*\[[^\]]+\])+\s*\]", prompt):
            value = literal_eval(match.group(0))
            if self._is_matrix(value):
                matrices.append(value)
        return matrices

    def _vector_literals(self, prompt: str) -> list[list[int | float]]:
        """Return vector literals from a prompt, excluding matrix rows."""
        without_matrices = re.sub(r"\[\s*\[[^\]]+\](?:\s*,\s*\[[^\]]+\])+\s*\]", " ", prompt)
        vectors: list[list[int | float]] = []
        for match in re.finditer(r"\[[^\[\]]+\]", without_matrices):
            value = literal_eval(match.group(0))
            if isinstance(value, list) and all(isinstance(item, (int, float)) for item in value):
                vectors.append(value)
        return vectors

    def _is_matrix(self, value: Any) -> bool:
        """Return whether a literal is a rectangular numeric matrix."""
        return (
            isinstance(value, list)
            and bool(value)
            and all(isinstance(row, list) and row for row in value)
            and len({len(row) for row in value}) == 1
            and all(isinstance(item, (int, float)) for row in value for item in row)
        )

    def _contains_matrix_multiply(self, prompt: str) -> bool:
        """Return whether prompt asks for matrix multiplication."""
        return "multiply" in prompt or "product" in prompt

    def _contains_matrix_add(self, prompt: str) -> bool:
        """Return whether prompt asks for matrix addition."""
        return "add" in prompt or "addition" in prompt or "plus" in prompt

    def _contains_matrix_subtract(self, prompt: str) -> bool:
        """Return whether prompt asks for matrix subtraction."""
        return "subtract" in prompt or "minus" in prompt

    def _first_integer(self, prompt: str) -> int | None:
        """Return the first integer in a prompt when present."""
        match = re.search(r"\d+", prompt)
        return int(match.group(0)) if match else None

    def _strip_prefix(self, prompt: str, prefix: str) -> str:
        """Remove an operation prefix from a prompt."""
        return re.sub(rf"^\s*{re.escape(prefix)}\s*", "", prompt).strip()

    def _clean_symbolic(self, expression: str) -> str:
        """Return canonical symbolic text for SymPy parsing."""
        expression = expression.strip()
        expression = re.sub(r"\bfor\s+[a-z]\b", "", expression).strip()
        return expression

    def _direct_expression(self, prompt: str) -> str | None:
        """Return a full safe-looking expression when the prompt is already math-like."""
        expression = prompt.replace(" ", "")
        if not re.fullmatch(r"[0-9e.+\-*/%()]+", expression):
            return None
        if self._operator_pattern.search(expression) is None:
            return None
        return expression

    def _natural_binary_expression(self, prompt: str) -> tuple[dict[str, Any], str | None, dict[str, Any]] | None:
        """Parse common natural-language binary arithmetic phrasing."""
        patterns = [
            (rf"(?P<left>{self._number})\s*(?:times|multiplied by)\s*(?P<right>{self._number})", "*"),
            (rf"(?P<left>{self._number})\s*(?:plus|added to)\s*(?P<right>{self._number})", "+"),
            (rf"(?P<left>{self._number})\s*(?:minus|less)\s*(?P<right>{self._number})", "-"),
            (rf"(?P<left>{self._number})\s*(?:divided by|over)\s*(?P<right>{self._number})", "/"),
            (rf"(?P<left>{self._number})\s*(?:modulo|mod|remainder)\s*(?P<right>{self._number})", "%"),
            (rf"(?P<left>{self._number})\s*(?:to the power of|power)\s*(?P<right>{self._number})", "**"),
        ]
        for pattern, operation in patterns:
            if match := re.search(pattern, prompt):
                return self._expression_payload(f"{match.group('left')}{operation}{match.group('right')}", operation)
        return None

    def _numbers(self, prompt: str) -> list[int | float]:
        """Return all numeric values present in a prompt."""
        return [self._parse_number(value) for value in re.findall(self._number, prompt)]

    def _parse_number(self, raw_value: str) -> int | float:
        """Parse a number while preserving integers where possible."""
        value = float(raw_value)
        return int(value) if value.is_integer() else value

    def _parse_ordinal(self, value: str) -> int:
        """Parse ordinal words or suffixed ordinal numbers."""
        if value in self._ordinal_values:
            return self._ordinal_values[value]
        return int(re.sub(r"(?:st|nd|rd|th)$", "", value))

    def _task_payload(self, operation: str, **parameters: Any) -> tuple[dict[str, Any], str, dict[str, Any]]:
        """Build entities and parameters for a named operation."""
        return dict(parameters), operation, dict(parameters)

    def _expression_payload(self, expression: str, operation: str | None) -> tuple[dict[str, Any], str | None, dict[str, Any]]:
        """Build entities and parameters for expression-based arithmetic."""
        return {"expression": expression}, operation, {"expression": expression}
