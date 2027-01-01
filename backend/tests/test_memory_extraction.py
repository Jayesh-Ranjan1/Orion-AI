"""Exercise rule extraction and the explicit, local-only review fallback."""

from contextlib import closing

import pytest

from app.application.services.memory_extraction import source_statements, validate_selections
from app.core.memory import extract
from app.infrastructure.llm.providers.ollama_provider import OllamaProvider
from app.main import create_app
from test_access import browser


@pytest.mark.parametrize(("text", "expected"), [
    ("My launch color is amber.", [("fact", "launch color = amber")]),
    ("I prefer dark mode. We decided to use SQLite.", [("preference", "dark mode"), ("decision", "use sqlite")]),
    ("We still need to test mobile. The demo is due Friday.", [
        ("pending", "test mobile"), ("deadline", "the demo is due friday")]),
    ("We finished the migration. We must file the release notes by Monday.", [
        ("completed", "the migration"), ("deadline", "we must file the release notes by monday")]),
    ("Fact: Runtime = Python\nDeadline: Release on Friday", [("fact", "runtime = python"),
                                                           ("deadline", "release on friday")]),
    ("Is my launch color amber? Maybe the demo is due Friday. My password is private.", []),
])
def test_natural_and_labeled_extraction(text, expected):
    assert [(kind, normalized) for kind, _, normalized in extract(text)] == expected


def test_model_can_only_select_original_user_statements():
    turns = [(1, "The migration uses a term index. API key: do not copy.")]
    sources = source_statements(turns)
    assert sources == [{"id": 0, "turn": 0, "text": "The migration uses a term index."}]
    result = validate_selections(
        '[{"id":9,"kind":"fact"},{"id":true,"kind":"fact"},{"id":0,"kind":"technical","value":"invented"},'
        '{"id":0,"kind":[]},{"id":0,"kind":"technical"},{"id":0,"kind":"fact"}]', sources,
    )
    assert [(p["kind"], p["value"]) for p in result] == [("technical", sources[0]["text"])]
    assert validate_selections("not JSON", sources) == []


def test_local_fallback_is_explicit_measured_and_reviewable(tmp_path, monkeypatch):
    monkeypatch.setenv("SEARXNG_URL", "")
    monkeypatch.setenv("RUNTIME_PROVIDER_CONFIG_PATH", str(tmp_path / "runtime.json"))
    app = create_app()
    a, b = browser(app), browser(app)
    calls = []

    async def offline(self):
        return {}

    monkeypatch.setattr(OllamaProvider, "inventory", offline)
    a.post("/chat", json={"message": "The migration uses a term index."}).raise_for_status()
    review = {"conversation_id": "default"}
    before = a.post("/history/review", json=review).json()
    assert before["points"] == [] and before["extraction"]["tokens"]["eval_count"] == 0
    assert b.post("/history/review", json={**review, "use_local": True}).status_code == 404

    async def inventory(self):
        return {"granite3.3:2b": {"digest": "fixture"}}

    async def generate(self, prompt):
        assert self._model == "granite3.3:2b" and self._expected_digest == "fixture"
        assert "The migration uses a term index." in prompt
        calls.append(prompt)
        self.usage = {"prompt_eval_count": 85, "eval_count": 12}
        return '[{"id":0,"kind":"technical"},{"id":999,"kind":"fact"}]'

    monkeypatch.setattr(OllamaProvider, "inventory", inventory)
    monkeypatch.setattr(OllamaProvider, "generate_response", generate)
    app.state.local_model_index.invalidate()
    data = a.post("/history/review", json={**review, "use_local": True}).json()
    assert data["extraction"]["tokens"] == {"prompt_eval_count": 85, "eval_count": 12}
    assert data["extraction"]["method"] == "OLLAMA" and data["extraction"]["latency_ms"] >= 0
    assert len(data["points"]) == 1 and data["points"][0]["source"] == "local_selection"
    assert a.post("/history/review", json=review).json() == data and len(calls) == 1
    with closing(app.state.sessions.connect()) as db:
        assert db.execute("SELECT count(*) FROM memory_point").fetchone() == (0,)
    a.post("/history/save", json={**review, "revision": data["revision"],
                                 "selected": {0: "Migration uses a SQLite term index."}}).raise_for_status()
    points = a.get("/memory/items").json()
    assert len(points) == 1 and points[0]["value"] == "Migration uses a SQLite term index."


def test_only_uncovered_sentences_go_to_optional_extraction(monkeypatch):
    async def offline(self):
        return {}

    monkeypatch.setattr(OllamaProvider, "inventory", offline)
    a = browser(create_app())
    a.post("/chat", json={"message": "I prefer dark mode."}).raise_for_status()

    async def forbid(self):
        pytest.fail("No model discovery should occur when all sentences were classified by rules")

    monkeypatch.setattr(OllamaProvider, "inventory", forbid)
    result = a.post("/history/review", json={"conversation_id": "default", "use_local": True}).json()
    assert result["extraction"]["method"] == "RULES"
    assert result["points"][0]["value"] == "dark mode"


def test_local_extraction_adds_to_existing_rules(tmp_path, monkeypatch):
    monkeypatch.setenv("RUNTIME_PROVIDER_CONFIG_PATH", str(tmp_path / "runtime.json"))

    async def offline(self):
        return {}

    monkeypatch.setattr(OllamaProvider, "inventory", offline)
    app = create_app()
    client = browser(app)
    client.post("/chat", json={"message": "I prefer dark mode. The migration uses a term index."}).raise_for_status()
    review = {"conversation_id": "default"}
    assert len(client.post("/history/review", json=review).json()["points"]) == 1

    async def installed(self):
        return {"granite3.3:2b": {}}

    async def generate(self, prompt):
        assert "dark mode" not in prompt
        return '[{"id":0,"kind":"technical"}]'

    monkeypatch.setattr(OllamaProvider, "inventory", installed)
    monkeypatch.setattr(OllamaProvider, "generate_response", generate)
    app.state.local_model_index.invalidate()
    data = client.post("/history/review", json={**review, "use_local": True}).json()
    assert [point["value"] for point in data["points"]] == ["dark mode", "The migration uses a term index."]
    assert client.get("/memory/items").json() == []
