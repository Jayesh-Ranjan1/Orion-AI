"""Purpose: describe built-in provider/model capabilities for routing."""

from app.core.model_router.models import Capability, ModelProfile


PROVIDER_MODEL_PROFILES: dict[str, list[ModelProfile]] = {
    "gemini": [
        ModelProfile(
            id="gemini-2.0-flash",
            display_name="Gemini 2.0 Flash",
            capabilities={
                Capability.TEXT_GENERATION,
                Capability.REASONING,
                Capability.STRUCTURED_OUTPUT,
                Capability.SUMMARIZATION,
                Capability.LONG_CONTEXT,
                Capability.VISION,
            },
            quality_score=82,
            latency_score=84,
            cost_score=78,
            context_score=88,
            priority=78,
        )
    ],
    "groq": [
        ModelProfile(
            id="llama-3.1-8b-instant",
            display_name="Llama 3.1 8B Instant",
            capabilities={
                Capability.TEXT_GENERATION,
                Capability.REASONING,
                Capability.CODE_GENERATION,
                Capability.STRUCTURED_OUTPUT,
                Capability.SUMMARIZATION,
                Capability.LOW_LATENCY,
            },
            quality_score=76,
            latency_score=96,
            cost_score=90,
            context_score=64,
            priority=84,
        ),
        ModelProfile(
            id="llama-3.3-70b-versatile",
            display_name="Llama 3.3 70B Versatile",
            capabilities={
                Capability.TEXT_GENERATION,
                Capability.REASONING,
                Capability.CODE_GENERATION,
                Capability.STRUCTURED_OUTPUT,
                Capability.SUMMARIZATION,
            },
            quality_score=86,
            latency_score=78,
            cost_score=75,
            context_score=76,
            priority=82,
        ),
    ],
    "grok": [
        ModelProfile(
            id="grok-3-mini",
            display_name="Grok 3 Mini",
            capabilities={
                Capability.TEXT_GENERATION,
                Capability.REASONING,
                Capability.CODE_GENERATION,
                Capability.STRUCTURED_OUTPUT,
                Capability.SUMMARIZATION,
                Capability.CURRENT_INFORMATION,
            },
            quality_score=84,
            latency_score=76,
            cost_score=70,
            context_score=78,
            priority=76,
        )
    ],
}
