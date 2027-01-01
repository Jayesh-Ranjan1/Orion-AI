"""End-to-end durability, vault consent, authorization and retrieval regressions."""

from contextlib import closing

from app.infrastructure.llm.providers.ollama_provider import OllamaProvider
from app.main import create_app
from test_access import browser


def test_recent_conversations_survive_restart_and_delete_keeps_memory(monkeypatch):
    async def offline(self):
        return {}

    monkeypatch.setattr(OllamaProvider, "inventory", offline)
    app = create_app()
    a, b = browser(app), browser(app)
    first, second = "a" * 32, "b" * 32
    route = "/history/conversations"

    def ask(id, prompt):
        response = a.post("/chat", json={"conversation_id": id, "message": prompt})
        response.raise_for_status()
        return response.json()

    ask(first, "Fact: Launch colour = amber")
    ask(second, "2+2")
    assert [row["id"] for row in a.get(route).json()] == [second, first]
    assert not a.get("/memory/items").json()
    assert a.get(f"{route}/{second}").json()[0]["orion_insight"]["execution_method"] == "CRE"
    paths = [b.get(f"{route}/{first}"), b.put(f"{route}/{first}", json={"title": "No"}),
             b.delete(f"{route}/{first}")]
    assert all(response.status_code == 404 for response in paths)
    assert not b.get(route).json()
    a.put(f"{route}/{first}", json={"title": "Launch plan"}).raise_for_status()
    restarted = create_app()
    reopened = browser(restarted)
    reopened.cookies.update(a.cookies)
    assert reopened.get(route).json()[0]["title"] == "Launch plan"
    assert reopened.get(f"{route}/{first}").json()[0]["prompt"] == "Fact: Launch colour = amber"
    draft = {"conversation_id": first}
    data = reopened.post("/history/review", json=draft).json()
    reopened.post("/history/save", json={**draft, "revision": data["revision"],
                                          "selected": {0: data["points"][0]["value"]}}).raise_for_status()
    assert len(reopened.get("/history").json()) == 2
    fact = reopened.post("/chat", json={"conversation_id": second, "message": "What is the launch color?"}).json()
    assert fact["response"] == "amber" and fact["orion_insight"]["execution_method"] == "MEMORY"
    reopened.delete(f"{route}/{first}").raise_for_status()
    assert reopened.get(f"{route}/{first}").status_code == 404
    assert len(reopened.get("/memory/items").json()) == 1
    with closing(restarted.state.sessions.connect()) as db:
        assert db.execute("SELECT prompt,result FROM chat_turn WHERE conversation_id=?", (first,)).fetchall() == [("", "{}")]
    denied = reopened.post("/chat", json={"conversation_id": first, "message": "Hi"})
    assert denied.status_code == 409


def test_relevance_project_synonyms_recency_and_conflicts(monkeypatch):
    async def offline(self):
        return {}

    monkeypatch.setattr(OllamaProvider, "inventory", offline)
    app = create_app()
    client = browser(app)
    client.post("/chat", json={"message": "Fact: Project Atlas colour = amber\nFact: Project Atlas colour = red\n"
                                        "Fact: Project Beacon colour = blue\nTechnical: Database = SQLite"}).raise_for_status()
    request = {"conversation_id": "default"}
    data = client.post("/history/review", json=request).json()
    client.post("/history/save", json={**request, "revision": data["revision"],
                                       "selected": {p["id"]: p["value"] for p in data["points"]}}).raise_for_status()
    store = app.state.sessions
    owner, _ = store.lookup(client.cookies.get("orion_session"))
    result = store.retrieve_memory(owner, "What is project Atlas color?")
    assert [p["value"] for p in result.points] == ["Project Atlas colour = red", "Project Atlas colour = amber"]
    assert all(p["conflict"] for p in result.points)
    assert store.memory.direct_fact(owner, "What is project Atlas color?") is None
    ambiguous = client.post("/chat", json={"message": "What is project Atlas color?"}).json()
    assert ambiguous["orion_insight"]["execution_method"] == "CLARIFICATION"
    assert ambiguous["orion_insight"]["actual_tokens"]["eval_count"] == 0
    assert store.memory.direct_fact(owner, "What is project Beacon color?")[0] == "blue"
    assert store.retrieve_memory(owner, "DB").points[0]["value"] == "Database = SQLite"
    assert store.retrieve_memory(owner, "tides").points == []


def test_credential_shaped_chat_is_not_cached_or_proposed_to_vault(monkeypatch, tmp_path):
    monkeypatch.setenv("RUNTIME_PROVIDER_CONFIG_PATH", str(tmp_path / "providers.json"))
    monkeypatch.setenv("VISITOR_MODEL", "gemma3:1b")

    async def inventory(self):
        return {"gemma3:1b": {}}

    async def generate(self, prompt):
        return "I cannot help with that value."

    monkeypatch.setattr(OllamaProvider, "inventory", inventory)
    monkeypatch.setattr(OllamaProvider, "generate_response", generate)
    app = create_app()
    client = browser(app)
    response = client.post("/chat", json={"message": "Fact: API key = fixture-value"}).json()
    assert response["orion_insight"]["used_llm"]
    assert response["orion_insight"]["cache_status"] == "Bypassed"
    assert "fixture-value" not in str(response["orion_insight"])
    review = client.post("/history/review", json={"conversation_id": "default"}).json()
    assert review["points"] == []
    assert client.get("/memory/items").json() == []


def test_case_sensitive_values_survive_review_and_require_clarification(monkeypatch):
    async def offline(self):
        return {}

    monkeypatch.setattr(OllamaProvider, "inventory", offline)
    app = create_app()
    client = browser(app)
    client.post("/chat", json={"message": "Fact: Deploy target = Prod_A\nFact: Deploy target = prod_a\n"
                                        "Fact: Source path = Src/Foo.py\nTechnical: variable = UserID"}).raise_for_status()
    request = {"conversation_id": "default"}
    review = client.post("/history/review", json=request).json()
    assert [point["value"] for point in review["points"]] == [
        "Deploy target = Prod_A", "Deploy target = prod_a", "Source path = Src/Foo.py", "variable = UserID",
    ]
    client.post("/history/save", json={**request, "revision": review["revision"],
                "selected": {p["id"]: p["value"] for p in review["points"]}}).raise_for_status()

    async def forbid(self):
        raise AssertionError("Exact conflicts and recalls must not contact Ollama.")

    monkeypatch.setattr(OllamaProvider, "inventory", forbid)
    data = client.post("/chat", json={"message": "What is the DEPLOY TARGET?"}).json()
    assert data["orion_insight"]["execution_method"] == "CLARIFICATION"
    assert data["orion_insight"]["actual_tokens"]["eval_count"] == 0
    assert client.post("/chat", json={"message": "What is the source path?"}).json()["response"] == "Src/Foo.py"
    owner, _ = app.state.sessions.lookup(client.cookies.get("orion_session"))
    points = app.state.sessions.retrieve_memory(owner, "deploy target").points
    assert {p["value"] for p in points} == {"Deploy target = Prod_A", "Deploy target = prod_a"}
    assert all(p["conflict"] for p in points)
