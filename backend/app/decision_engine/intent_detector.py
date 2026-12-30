"""Purpose: classify incoming messages and preserve local-processing payloads."""

from dataclasses import dataclass
from enum import Enum

from app.core.reasoning.intent import ReasoningIntent
from app.core.reasoning.parser import TaskParser


class Intent(str, Enum):
    """Supported Decision Engine intents."""

    GREETING = "greeting"
    CALCULATOR = "calculator"
    LOCAL_KNOWLEDGE = "local_knowledge"
    GENERAL = "general"

    @property
    def display_name(self) -> str:
        """Return the public display name for response metadata."""
        if self is Intent.LOCAL_KNOWLEDGE:
            return "Local Knowledge"

        return self.value.title()


@dataclass(frozen=True)
class DetectedIntent:
    """Intent classification plus the payload a handler should receive."""

    intent: Intent
    handler_input: str


class IntentDetector:
    """Detect the high-level intent of a user message."""

    _greetings = {
        "hi",
        "hello",
        "hey",
        "good morning",
        "good evening",
    }
    _local_knowledge_questions = {
        "who are you",
        "what is orion",
        "who made you",
        "what can you do",
        "how do you work",
        "what is mission control",
    }
    _cre_math_intents = {
        ReasoningIntent.ARITHMETIC.value,
        ReasoningIntent.SCIENTIFIC.value,
        ReasoningIntent.ALGEBRA.value,
        ReasoningIntent.LINEAR_ALGEBRA.value,
    }

    def __init__(self, task_parser: TaskParser | None = None) -> None:
        """Create a detector with an injectable CRE task parser."""
        self._task_parser = task_parser or TaskParser()

    def detect(self, message: str) -> DetectedIntent:
        """Classify a message and provide the correct handler input."""
        normalized_message = self._normalize(message)

        if normalized_message in self._greetings:
            return DetectedIntent(intent=Intent.GREETING, handler_input=message)

        if self._is_cre_math_request(message):
            return DetectedIntent(intent=Intent.CALCULATOR, handler_input=message)

        if self._is_local_knowledge_request(normalized_message):
            return DetectedIntent(intent=Intent.LOCAL_KNOWLEDGE, handler_input=normalized_message)

        return DetectedIntent(intent=Intent.GENERAL, handler_input=message)

    def extract_calculation_expression(self, message: str) -> str | None:
        """Return a CRE-parsed expression when the math request has one."""
        task = self._task_parser.parse(message)
        expression = task.parameters.get("expression")
        return str(expression) if task.intent in self._cre_math_intents and expression else None

    def _normalize(self, message: str) -> str:
        """Normalize message text for classification."""
        return message.strip().lower().rstrip("!.?")

    def _is_local_knowledge_request(self, normalized_message: str) -> bool:
        """Return whether the message matches a local knowledge template."""
        return normalized_message in self._local_knowledge_questions

    def _is_cre_math_request(self, message: str) -> bool:
        """Return whether the CRE can classify the message as local math."""
        task = self._task_parser.parse(message)
        return task.intent in self._cre_math_intents and task.operation is not None

