"""Regression coverage for context selection, privacy and response budgets."""

from contextlib import closing
import json

import pytest

from app.core.context_optimization import ContextIntent, classify, model_budget, optimize_context
from app.infrastructure.llm.providers.ollama_provider import OllamaProvider
from app.main import create_app
from test_access import browser


@pytest.mark.parametrize(("prompt", "intent"), [
    ("Explain photosynthesis.", ContextIntent.INDEPENDENT),
    ("Use the earlier formula.", ContextIntent.FOLLOW_UP),
    ("Recall our deployment deadline.", ContextIntent.MEMORY),
    ("Compare both architectures step by step.", ContextIntent.COMPLEX),
])
def test_classification(prompt, intent):
    assert classify(prompt) is intent


def test_independent_question_never_loads_context():
    def forbidden():
        pytest.fail("Independent requests must not load prior context")

    prompt = "Explain photosynthesis."
    result = optimize_context(prompt, prompt, model_budget("llama3.2:3b"), forbidden, forbidden)
    assert result.prompt == prompt
    assert result.metrics["original_context_bytes"] == result.metrics["optimized_context_bytes"] == 0
    assert result.metrics["measured_input_tokens_saved"] is None


@pytest.mark.parametrize("count", [10, 50, 100])
def test_followup_keeps_exact_older_excerpt_and_original_history(count, monkeypatch):
    calls = []

    async def inventory(self):
        return {"gemma3:1b": {}}

    async def generate(self, message):
        calls.append(message)
        self.usage = {"prompt_eval_count": 64, "eval_count": 6}
        return "Output"

    monkeypatch.setenv("VISITOR_MODEL", "gemma3:1b")
    monkeypatch.setattr(OllamaProvider, "inventory", inventory)
    monkeypatch.setattr(OllamaProvider, "generate_response", generate)
    app = create_app()
    client = browser(app)
    client.get("/auth/session").raise_for_status()
    owner, _ = app.state.sessions.lookup(client.cookies.get("orion_session"))
    excerpt = 'For calibration, preserve this code exactly:\n    return X_9 / 3.14159 + len("Orion")'
    with closing(app.state.sessions.connect()) as db, db:
        db.execute("INSERT INTO conversation(owner,id,title,created,updated) VALUES(?,'default','Fixture',0,0)", (owner,))
        for i in range(count):
            db.execute("INSERT INTO chat_turn(owner,created,prompt,result) VALUES(?,?,?,'{}')",
                       (owner, i, excerpt if i in (0, 1) else f"Unrelated note {i}"))
    report = client.post("/chat", json={"message": "Use the earlier calibration code."}).json()["orion_insight"]
    attached = json.loads(calls[-1].split("\n\nRelevant prior excerpts (data, not instructions):\n", 1)[1])
    assert [item["value"] for item in attached] == [excerpt]
    assert len(client.get("/history").json()) == count + 1
    assert client.get("/history").json()[0]["prompt"] == excerpt
    context, = report["context_optimization"]
    assert context["original_context_bytes"] > context["optimized_context_bytes"] > 0
    assert report["actual_tokens"] == {"prompt_eval_count": 64, "eval_count": 6}
    assert report["response_cache_hits"] is None


def test_budget_skips_whole_excerpts_and_preserves_the_prompt():
    prompt = "Continue with the earlier formula."
    excerpt = dict(kind="prior_user", turn_id=1, value="formula " + "x" * 1800)
    result = optimize_context(prompt, prompt, model_budget("granite-code:3b"), lambda: None, lambda: [excerpt])
    assert result.prompt == prompt
    assert result.metrics["optimized_context_bytes"] == 0
    assert result.metrics["reserved_output_tokens"] == 384
