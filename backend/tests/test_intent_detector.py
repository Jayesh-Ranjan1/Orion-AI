"""Purpose: verify intent detection and CRE math classification."""

from app.decision_engine.intent_detector import Intent, IntentDetector


def test_detector_classifies_greetings() -> None:
    """Greeting examples should be classified locally."""
    detector = IntentDetector()

    for message in ["hello", "hi", "hey", "good morning", "good evening"]:
        detected = detector.detect(message)
        assert detected.intent is Intent.GREETING


def test_detector_routes_math_to_cre_with_original_prompt() -> None:
    """Math prompts should preserve the original message for CRE parsing."""
    detector = IntentDetector()

    examples = [
        "What's 58 * 4?",
        "What is 58 multiplied by 4?",
        "Calculate 75+25",
        "Can you solve 18/3?",
        "How much is 48 x 12?",
        "Find the value of 8^4.",
        "Please calculate 125 / 5.",
        "What is the second multiple of 2?",
        "Square root of 144",
        "sin(90 degrees)",
    ]

    for message in examples:
        detected = detector.detect(message)
        assert detected.intent is Intent.CALCULATOR
        assert detected.handler_input == message


def test_detector_keeps_expression_extraction_for_legacy_compatibility() -> None:
    """Legacy extraction should remain available while CalculatorHandler retires."""
    detector = IntentDetector()

    assert detector.extract_calculation_expression("What's 58 * 4?") == "58*4"
    assert detector.extract_calculation_expression("Find the value of 8^4.") == "8**4"


def test_detector_classifies_local_knowledge() -> None:
    """Known local knowledge prompts should not fall through to the LLM."""
    detector = IntentDetector()

    for message in ["Who are you?", "What is Orion?", "What is Mission Control?"]:
        detected = detector.detect(message)
        assert detected.intent is Intent.LOCAL_KNOWLEDGE


def test_detector_leaves_unknown_expression_for_llm() -> None:
    """Unknown non-math requests should remain general."""
    detector = IntentDetector()

    detected = detector.detect("Write a Python function to reverse a linked list.")

    assert detected.intent is Intent.GENERAL


def test_detector_rejects_malformed_math() -> None:
    """Malformed arithmetic should fall through instead of being handled locally."""
    detector = IntentDetector()

    detected = detector.detect("What is 4 / ?")

    assert detected.intent is Intent.GENERAL
