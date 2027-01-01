"""Verify session memory through HTTP and the local generation boundary."""

import sqlite3

from app.core.memory import extract
from app.infrastructure.llm.providers.ollama_provider import OllamaProvider
from app.main import create_app
from test_access import browser
from conftest import PASSWORD


def save_points(client):
    draft = {"conversation_id": "default"}
    review = client.post("/history/review", json=draft)
    review.raise_for_status()
    data = review.json()
    client.post("/history/save", json={**draft, "revision": data["revision"],
                "selected": {p["id"]: p["value"] for p in data["points"]}}).raise_for_status()


def test_extract_categories_and_skip_secrets():
    points = extract("Fact: Location = Tokyo\nRequirement: Keep it local\nDecision: Color = amber\n"
                     "I prefer SQLite\nCompleted: Build\nPending: Packaging\nFact: password = example")
    assert [point[0] for point in points] == ["fact", "requirement", "decision", "preference", "completed", "pending"]


def test_memory_followup_conflict_isolation_and_deletion(monkeypatch):
    monkeypatch.setenv("VISITOR_MODEL", "gemma3:1b")
    app = create_app()
    prompts = []

    async def models(self):
        return {"gemma3:1b": {}}

    async def generate(self, message):
        prompts.append(message)
        self.usage = {"eval_count": 4}
        return "Fact: This model output must not become memory."

    monkeypatch.setattr(OllamaProvider, "inventory", models)
    monkeypatch.setattr(OllamaProvider, "generate_response", generate)
    a, b = browser(app), browser(app)
    assert not a.get("/memory").json()["enabled"]
    a.put("/memory", json={"enabled": True, "days": 1}).raise_for_status()

    def ask(client, message):
        return client.post("/chat", json={"message": message}).json()["orion_insight"]

    ask(a, "Decision: Launch color = amber")
    ask(a, "Decision: Launch color = amber")
    ask(a, "Decision: Launch color = blue")
    save_points(a)
    question = "What launch color did we choose?"
    report = ask(a, question)
    assert report["memory_status"] == "HIT"
    assert report["memory_hits"] == 1 and report["memory_stored_points"] == 2
    assert report["memory_context_bytes"] == 0 and report["memory_retrieval_ms"] >= 0
    assert report["response_cache_hits"] is None
    assert report["actual_tokens"]["eval_count"] == 0
    assert report["execution_method"] == "CLARIFICATION"
    assert "model output" not in prompts[-1]

    b.put("/memory", json={"enabled": True}).raise_for_status()
    assert ask(b, question)["memory_status"] == "MISS"
    assert "amber" not in prompts[-1].lower()
    assert ask(a, "2+2")["execution_method"] == "CRE"
    assert len(a.get("/history").json()) == 5

    with sqlite3.connect(app.state.sessions.path) as db:
        assert db.execute("SELECT COUNT(*) FROM memory_point").fetchone()[0] == 2
        db.execute("UPDATE memory_point SET updated=0")
        db.execute("UPDATE chat_turn SET created=0")
    assert ask(a, question)["memory_status"] == "MISS"
    a.put("/memory", json={"enabled": False}).raise_for_status()
    assert ask(a, question)["memory_status"] is None
    assert "amber" not in prompts[-1].lower()
    assert len(a.get("/history").json()) == 7


def test_management_survives_restart_and_is_session_scoped(monkeypatch):
    async def offline(self):
        return {}

    monkeypatch.setattr(OllamaProvider, "inventory", offline)
    app = create_app()
    a = browser(app)
    a.put("/memory", json={"enabled": True}).raise_for_status()
    a.post("/chat", json={"message": "Technical note: Runtime = SQLite"}).raise_for_status()
    save_points(a)
    items = a.get("/memory/items").json()
    assert len(items) == 1 and items[0]["kind"] == "technical"
    point = items[0]["id"]
    restarted = create_app()
    b = browser(restarted)
    path = f"/memory/items/{point}"
    assert b.delete(path).status_code == 404
    b.cookies.update(a.cookies)
    assert b.get("/memory/items").json() == items
    assert b.put(path, json={"value": "api_key = sensitive"}).status_code == 422
    b.put(path, json={"value": "Runtime = Python"}).raise_for_status()
    assert b.get("/memory/items").json()[0]["turn_id"] == items[0]["turn_id"]
    assert b.get("/memory/items").json()[0]["value"] == "Runtime = Python"
    b.delete(path).raise_for_status()
    assert b.get("/memory/items").json() == []
    context = restarted.state.sessions.retrieve_memory(
        restarted.state.sessions.lookup(b.cookies.get("orion_session"))[0], "What runtime?"
    )
    assert (context.points, context.recent, context.stored_points) == ([], [], 0)
    b.post("/auth/login", json={"password": PASSWORD}).raise_for_status()
    assert not b.get("/memory").json()["enabled"]
    assert b.get("/memory/items").json() == []


def test_context_budget(monkeypatch):
    monkeypatch.setenv("VISITOR_MODEL", "gemma3:1b")
    app = create_app()
    prompts = []

    async def models(self):
        return {"gemma3:1b": {}}

    async def generate(self, message):
        prompts.append(message)
        return "ok"

    monkeypatch.setattr(OllamaProvider, "inventory", models)
    monkeypatch.setattr(OllamaProvider, "generate_response", generate)
    client = browser(app)
    client.put("/memory", json={"enabled": True}).raise_for_status()
    notes = "\n".join(f"Fact: orchard {i} " + ("plum " * 40).strip() for i in range(4))
    client.post("/chat", json={"message": notes}).raise_for_status()
    save_points(client)
    query = "Recall orchard plum notes."
    report = client.post("/chat", json={"message": query}).json()["orion_insight"]
    assert report["memory_status"] == "HIT"
    assert 0 < len(report["memory_items"]) < 4
    assert len(prompts[-1].split("\n", 4)[-1].encode()) <= 600
    long = "Recall orchard plum " + "word " * 220
    client.post("/chat", json={"message": long}).raise_for_status()
    assert prompts[-1] == long.strip() or prompts[-1] == long
