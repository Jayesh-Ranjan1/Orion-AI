"""Purpose: route mathematical requests through the Computational Reasoning Engine."""

from app.core.reasoning.engine import ComputationalReasoningEngine
from app.decision_engine.handlers.calculator_handler import CalculatorHandler


class ComputationalReasoningHandler:
    """Handler that uses the CRE for local math before any LLM fallback."""

    calls_llm = False

    def __init__(
        self,
        reasoning_engine: ComputationalReasoningEngine | None = None,
        legacy_calculator: CalculatorHandler | None = None,
    ) -> None:
        """Create a CRE-backed handler with a temporary legacy calculator fallback."""
        self._reasoning_engine = reasoning_engine or ComputationalReasoningEngine()
        self._legacy_calculator = legacy_calculator or CalculatorHandler()
        self._reset_metadata()

    async def handle(self, message: str) -> str:
        """Return a local CRE answer or mark the request for LLM fallback."""
        self._reset_metadata()
        result = self._reasoning_engine.execute(message)
        self.last_processing_time_ms = result.processing_time_ms

        if result.success and result.answer is not None:
            self.last_cre_used = True
            self.last_reasoning_module = result.module
            self.last_operation = str(result.metadata.get("operation", "unknown"))
            self.last_reasoning_type = str(result.metadata.get("reasoning_type", "Computational"))
            self.last_local_library_used = result.metadata.get("local_library_used")
            self.last_reason = f"CRE solved {self.last_operation} locally."
            return result.answer

        legacy_response = await self._legacy_calculator.handle(message)
        if legacy_response not in {
            "I could not calculate that expression safely.",
            "Cannot divide by zero.",
        }:
            self.last_cre_used = False
            self.last_reasoning_module = "CalculatorHandler"
            self.last_operation = "legacy_calculator"
            self.last_reasoning_type = "Arithmetic"
            self.last_reason = "Legacy calculator handled the request while CRE returned fallback."
            return legacy_response

        self.last_requires_llm_fallback = bool(result.requires_llm)
        self.last_reason = result.unsupported_reason or "CRE could not solve this request locally."
        return ""

    def _reset_metadata(self) -> None:
        """Reset per-request metadata consumed by the Decision Engine."""
        self.last_used_llm = False
        self.last_provider = "Local"
        self.last_cache_status = "Bypassed"
        self.last_response_source = "CRE"
        self.last_cache_lookup_time_ms = 0
        self.last_provider_time_ms = 0
        self.last_processing_time_ms = 0
        self.last_cre_used = False
        self.last_reasoning_module: str | None = None
        self.last_operation: str | None = None
        self.last_reasoning_type: str | None = None
        self.last_local_library_used: str | None = None
        self.last_reason = "CRE attempted local mathematical reasoning."
        self.last_requires_llm_fallback = False

