"""Exercise Sprint 9.12 across the real HTTP boundary without starting or downloading models."""

import pytest

from app.core.model_router.local_registry import CODE, DEFAULTS, GEMMA, GRANITE, LLAMA, LocalPolicy
from app.infrastructure.llm.providers.ollama_provider import OllamaProvider
from app.main import create_app
from conftest import admin_client
from test_access import browser


@pytest.fixture
def environment(monkeypatch, tmp_path):
    monkeypatch.setenv("RUNTIME_PROVIDER_CONFIG_PATH", str(tmp_path / "providers.json"))
    monkeypatch.setenv("VISITOR_MODEL", GEMMA)
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_MODEL", "manual:test")
    monkeypatch.setenv("PROVIDER_EXECUTION_MODE", "AUTOMATIC")
    inventory = {name: {"size": 200, "digest": name} for name in DEFAULTS.values()}
    calls = []

    async def discover(self):
        calls.append("discovery")
        return inventory.copy()

    async def generate(self, prompt):
        calls.append(self._model)
        self.usage = {"eval_count": 3}
        return "Local model reply."

    monkeypatch.setattr(OllamaProvider, "inventory", discover)
    monkeypatch.setattr(OllamaProvider, "generate_response", generate)
    return create_app(), inventory, calls


@pytest.mark.parametrize(("prompt", "expected"), [
    ("Define inertia", GEMMA), ("Let us talk about travel", LLAMA),
    ("Summarize the following Python documentation", GRANITE), ("Generate JSON for a shopping list", GRANITE),
    ("Write a Python function", CODE), ("Debug this traceback", CODE),
    ("Write a poem about autumn", LLAMA), ("Explain why tides change", LLAMA),
])
def test_visitor_automatic_execution(environment, prompt, expected):
    app, _, calls = environment
    report = browser(app).post("/chat", json={"message": prompt}).json()["orion_insight"]
    assert report["execution_mode"] == "AUTOMATIC"
    assert report["selected_model"] == expected
    assert report["provider"] == "Ollama"
    assert report["local_executions"][-1]["usage"] == {"eval_count": 3}
    assert calls == ["discovery", expected]


@pytest.mark.parametrize("prompt", ["2+2", "Solve 2x+5=15", "sin(90 degrees)"])
def test_cre_never_discovers_or_loads_models(environment, prompt):
    app, _, calls = environment
    report = browser(app).post("/chat", json={"message": prompt}).json()["orion_insight"]
    assert report["cre_used"] and not report["used_llm"]
    assert calls == []


def test_developer_policy_permissions_and_fallback(environment):
    app, inventory, calls = environment
    visitor, admin = browser(app), admin_client(app)
    path = "/provider/local-policy"
    assert visitor.get(path).status_code == 403
    policy = admin.get(path).json()["policy"]
    inventory["new:local"] = {"size": 300}
    assert admin.get(path).json()["inventory"]["new:local"]["capabilities"] == []
    assert visitor.put(path, json=policy).status_code == 403
    policy["visitor_models"] = [GEMMA]
    assert admin.put(path, json=policy).status_code == 200
    ask = {"message": "Debug this traceback"}
    report = visitor.post("/chat", json=ask).json()["orion_insight"]
    assert report["selected_model"] == GEMMA and report["fallback_used"]
    assert admin.post("/chat", json=ask).json()["orion_insight"]["selected_model"] == CODE
    assert admin.get("/provider/status").json()["model"] == "manual:test"
    inventory.pop(GEMMA)
    app.state.local_model_index.invalidate()
    calls.clear()
    report = visitor.post("/chat", json=ask).json()["orion_insight"]
    assert not report["used_llm"] and not report["selected_model"] and calls == ["discovery"]
    assert "eligible" in report["reason"]


def test_auto_cache_tracks_session_model_and_digest(environment):
    app, inventory, calls = environment
    a, b = admin_client(app), admin_client(app)
    path = "/provider/local-policy"
    ask = {"message": "Explain why leaves change color"}
    for client in (a, a, b):
        client.post("/chat", json=ask).raise_for_status()
    assert calls.count(LLAMA) == 2
    inventory[LLAMA]["digest"] = "updated"
    app.state.local_model_index.invalidate()
    a.post("/chat", json=ask).raise_for_status()
    assert calls.count(LLAMA) == 3
    policy = a.get(path).json()["policy"]
    policy["preferences"]["reasoning"] = GRANITE
    a.put(path, json=policy).raise_for_status()
    assert a.post("/chat", json=ask).json()["orion_insight"]["selected_model"] == GRANITE
    assert calls.count(GRANITE) == 1


def test_oversized_missing_and_unassigned_models_are_not_selected():
    policy = LocalPolicy(fallback=GEMMA)
    inventory = {LLAMA: {"size": 14 * 1024**3}, "unknown:local": {}}
    assert not policy.select("reasoning", inventory, False)[0]
    inventory[GEMMA] = {}
    assert policy.select("reasoning", inventory, True)[0] == GEMMA


def test_manual_uses_saved_model_visitor_still_auto(environment, monkeypatch):
    app, _, calls = environment
    monkeypatch.setenv("PROVIDER_EXECUTION_MODE", "MANUAL")
    admin = admin_client(app)
    ask = {"message": "Debug this traceback"}
    report = admin.post("/chat", json=ask).json()["orion_insight"]
    assert report["execution_mode"] == "MANUAL"
    assert report["selected_model"] == "manual:test"
    assert report["local_executions"][-1]["usage"] == {"eval_count": 3}
    assert calls == ["manual:test"]
    assert browser(app).post("/chat", json=ask).json()["orion_insight"]["selected_model"] == CODE
    assert admin.get("/provider/status").json()["execution_mode"] == "MANUAL"


def test_model_replaced_after_selection_is_not_loaded(monkeypatch):
    import asyncio
    from app.core.errors import LLMProviderDiagnosticError, ProviderFailure

    async def changed(self, client):
        return {GEMMA: {"digest": "new"}}

    monkeypatch.setattr(OllamaProvider, "_models", changed)
    with pytest.raises(LLMProviderDiagnosticError) as exc:
        asyncio.run(OllamaProvider(GEMMA, expected_digest="old").generate_response("hello"))
    assert exc.value.failure == ProviderFailure.LOCAL_MODEL_MISSING
