"""Purpose: verify the /chat endpoint always routes through the Decision Engine."""

from pathlib import Path
from uuid import uuid4

from conftest import admin_client

from app.main import create_app


def build_client_without_api_key(monkeypatch):
    """Build a test client with no provider API key configured."""
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    runtime_path = Path.cwd() / ".pytest-runtime" / f"provider-{uuid4()}.json"
    monkeypatch.setenv("RUNTIME_PROVIDER_CONFIG_PATH", str(runtime_path))

    return admin_client(create_app())


def test_chat_greeting_stays_local_without_api_key(monkeypatch) -> None:
    """Greeting requests should not construct or call the LLM provider."""
    client = build_client_without_api_key(monkeypatch)

    response = client.post("/chat", json={"message": "hello"})

    assert response.status_code == 200
    body = response.json()
    assert body["response"] == "Hello! How can I help you today?"
    assert body["orion_insight"]["intent"] == "Greeting"
    assert body["orion_insight"]["handler"] == "GreetingHandler"
    assert body["orion_insight"]["provider"] == "Local"
    assert body["orion_insight"]["used_llm"] is False
    assert body["orion_insight"]["cre_used"] is False


def test_chat_calculator_uses_cre_without_api_key(monkeypatch) -> None:
    """Calculator requests should route through CRE and never need an API key."""
    client = build_client_without_api_key(monkeypatch)

    response = client.post("/chat", json={"message": "What's 58 * 4?"})

    assert response.status_code == 200
    body = response.json()
    assert body["response"] == "232"
    insight = body["orion_insight"]
    assert insight["intent"] == "Calculator"
    assert insight["handler"] == "HybridReasoningEngine"
    assert insight["provider"] == "Local"
    assert insight["used_llm"] is False
    assert insight["cre_used"] is True
    assert insight["reasoning_module"] == "ArithmeticModule"
    assert insight["operation"] == "*"
    assert insight["reasoning_type"] == "Arithmetic"


def test_chat_scientific_uses_cre_without_api_key(monkeypatch) -> None:
    """Scientific math should route through CRE and never need an API key."""
    client = build_client_without_api_key(monkeypatch)

    response = client.post("/chat", json={"message": "sin(90 degrees)"})

    assert response.status_code == 200
    body = response.json()
    assert body["response"] == "1"
    insight = body["orion_insight"]
    assert insight["intent"] == "Calculator"
    assert insight["handler"] == "HybridReasoningEngine"
    assert insight["provider"] == "Local"
    assert insight["used_llm"] is False
    assert insight["cre_used"] is True
    assert insight["reasoning_module"] == "ScientificModule"
    assert insight["operation"] == "sin"
    assert insight["reasoning_type"] == "Scientific"


def test_chat_local_knowledge_stays_local_without_api_key(monkeypatch) -> None:
    """Local knowledge requests should not construct or call the LLM provider."""
    client = build_client_without_api_key(monkeypatch)

    response = client.post("/chat", json={"message": "What is Orion?"})

    assert response.status_code == 200
    body = response.json()
    assert "Orion" in body["response"]
    assert body["orion_insight"]["intent"] == "Local Knowledge"
    assert body["orion_insight"]["handler"] == "LocalKnowledgeHandler"
    assert body["orion_insight"]["provider"] == "Local"
    assert body["orion_insight"]["used_llm"] is False
    assert body["orion_insight"]["cre_used"] is False


def test_chat_general_uses_llm_path_and_returns_friendly_missing_key_error(monkeypatch) -> None:
    """General requests should expose a friendly provider failure through EOE metadata."""
    client = build_client_without_api_key(monkeypatch)
    from app.core.errors import LLMConfigurationError
    from app.infrastructure.llm.providers.groq_provider import GroqProvider

    async def reject(self, message):
        raise LLMConfigurationError("Provider API key is required.")

    monkeypatch.setenv("GROQ_API_KEY", "test-fixture-key")
    monkeypatch.setattr(GroqProvider, "generate_response", reject)

    response = client.post("/chat", json={"message": "Explain recursion"})

    assert response.status_code == 200
    body = response.json()
    assert body["response"].startswith("Orion could not complete")
    insight = body["orion_insight"]
    assert insight["handler"] == "HybridReasoningEngine"
    assert insight["used_llm"] is True
    assert insight["confidence"] == 85
    assert insight["execution_id"].startswith("HRE-")
    assert insight["execution_trace"]["errors"]
    assert "traceback" not in body["response"].lower()


def test_local_handlers_do_not_touch_cache(monkeypatch) -> None:
    """Greeting, CRE math, and local knowledge paths should bypass LLM cache."""
    client = build_client_without_api_key(monkeypatch)
    client.delete("/cache")

    assert client.post("/chat", json={"message": "hello"}).status_code == 200
    assert client.post("/chat", json={"message": "58 * 4"}).status_code == 200
    assert client.post("/chat", json={"message": "Square root of 144"}).status_code == 200
    assert client.post("/chat", json={"message": "Who are you?"}).status_code == 200

    stats = client.get("/cache/stats").json()
    assert stats["hits"] == 0
    assert stats["misses"] == 0
    assert stats["entries"] == 0
    assert stats["estimated_api_calls_saved"] == 0


def test_chat_symbolic_algebra_uses_cre_without_api_key(monkeypatch) -> None:
    """Supported symbolic algebra should route through CRE and never need an API key."""
    client = build_client_without_api_key(monkeypatch)

    response = client.post("/chat", json={"message": "Solve 2x + 5 = 15"})

    assert response.status_code == 200
    body = response.json()
    assert body["response"] == "x = 5"
    insight = body["orion_insight"]
    assert insight["handler"] == "HybridReasoningEngine"
    assert insight["provider"] == "Local"
    assert insight["used_llm"] is False
    assert insight["cre_used"] is True
    assert insight["reasoning_module"] == "AlgebraModule"
    assert insight["operation"] == "solve_linear"
    assert insight["reasoning_type"] == "Symbolic Algebra"
    assert insight["local_library_used"] == "SymPy"


def test_chat_linear_algebra_uses_cre_without_api_key(monkeypatch) -> None:
    """Supported matrix operations should route through CRE and never need an API key."""
    client = build_client_without_api_key(monkeypatch)

    response = client.post("/chat", json={"message": "Find determinant of [[1,2],[3,4]]"})

    assert response.status_code == 200
    body = response.json()
    assert body["response"] == "-2"
    insight = body["orion_insight"]
    assert insight["handler"] == "HybridReasoningEngine"
    assert insight["provider"] == "Local"
    assert insight["used_llm"] is False
    assert insight["cre_used"] is True
    assert insight["reasoning_module"] == "LinearAlgebraModule"
    assert insight["operation"] == "determinant"
    assert insight["reasoning_type"] == "Linear Algebra"
    assert insight["local_library_used"] == "SymPy"



