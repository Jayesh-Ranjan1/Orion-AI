"""Exercise durable migration and retrieval without touching a live Orion database."""

from contextlib import closing
import sqlite3
import time

import pytest

from app.core.access import SessionStore
from app.infrastructure.storage import migrations
from app.infrastructure.llm.providers.ollama_provider import OllamaProvider
from app.main import create_app
from conftest import admin_client
from test_access import browser


def legacy_db(path):
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript(migrations.BASE_SCHEMA)
        stamp = int(time.time() * 1000)
        db.execute("INSERT INTO browser_session VALUES('owner',0,?)", (int(time.time()) + 300,))
        db.execute("INSERT INTO chat_turn VALUES(1,'owner',?,'original prompt','{\"response\":\"old reply\"}')",
                   (stamp,))
        db.execute("INSERT INTO conversation_memory VALUES('owner',?,1,'legacy')", (stamp,))
        db.execute("""INSERT INTO memory_point(owner,kind,value,normalized,topic,turn,updated)
                      VALUES('owner','fact','Launch color = amber','launch color = amber','launch color',1,?)""",
                   (stamp,))


def test_legacy_upgrade_preserves_history_indexes_and_backups(tmp_path):
    path = tmp_path / "legacy.sqlite3"
    legacy_db(path)
    url = f"sqlite:///{path}"
    with closing(sqlite3.connect(path)) as writer:
        writer.execute("PRAGMA journal_mode=WAL")
        with writer:
            writer.execute("UPDATE chat_turn SET result=?", ('{"response":"committed WAL reply"}',))
        store = SessionStore(url)
        assert store.history("owner")[0]["response"] == "committed WAL reply"
    result = store.retrieve_memory("owner", "launch color")
    assert result.stored_points == 1 and result.points[0]["turn_id"] == 1
    with closing(store.connect()) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (migrations.SCHEMA_VERSION,)
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    SessionStore(url).history("owner")
    backup, = tmp_path.glob("*.pre-v*.sqlite3")
    with closing(sqlite3.connect(backup)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (0,)
        assert db.execute("SELECT prompt FROM chat_turn").fetchone() == ("original prompt",)
        assert db.execute("SELECT result FROM chat_turn").fetchone() == ('{"response":"committed WAL reply"}',)
        assert db.execute("SELECT count(*) FROM memory_term").fetchone() == (0,)


def test_failed_migration_rolls_back_and_can_retry(tmp_path, monkeypatch):
    path = tmp_path / "legacy.sqlite3"
    legacy_db(path)
    original = migrations._storage_indexes

    def fail(db):
        original(db)
        raise RuntimeError("simulated migration error")

    monkeypatch.setattr(migrations, "_storage_indexes", fail)
    url = f"sqlite:///{path}"
    store = SessionStore(url)
    with pytest.raises(RuntimeError, match="simulated"):
        store.history("owner")
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (0,)
        assert db.execute("SELECT value FROM memory_point").fetchone() == ("Launch color = amber",)
        assert db.execute("SELECT count(*) FROM memory_term").fetchone() == (0,)
    monkeypatch.setattr(migrations, "_storage_indexes", original)
    assert store.retrieve_memory("owner", "amber").stored_points == 1


def test_future_schema_is_not_modified(tmp_path):
    path = tmp_path / "future.sqlite3"
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA user_version=999")
    with pytest.raises(RuntimeError, match="newer"):
        SessionStore(f"sqlite:///{path}").history("owner")
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (999,)


def test_v3_memory_migration_preserves_existing_ids_and_does_not_reconstruct(tmp_path):
    path = tmp_path / "case.sqlite3"
    legacy_db(path)
    with closing(sqlite3.connect(path)) as db, db:
        migrations._storage_indexes(db)
        migrations._conversations(db)
        db.execute("PRAGMA user_version=3")
        db.execute("UPDATE memory_point SET value='Deploy target = Prod_A',normalized='deploy target = prod_a',"
                   "topic='deploy target'")
        db.execute("UPDATE chat_turn SET prompt='Fact: Deploy target = prod_a'")
    store = SessionStore(f"sqlite:///{path}")
    with closing(store.connect()) as db, db:
        assert db.execute("SELECT id,value,normalized FROM memory_point").fetchall() == [
            (1, "Deploy target = Prod_A", "Deploy target = Prod_A"),
        ]
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        store.memory.save_selected(db, "owner", int(time.time() * 1000), [(1, "fact", "Deploy target = prod_a")])
        assert db.execute("SELECT count(*) FROM memory_point").fetchone() == (2,)
        index = next(row[1] for row in db.execute("PRAGMA index_list(memory_point)") if row[3] == "u")
        assert {row[4] for row in db.execute("SELECT * FROM pragma_index_xinfo(?) WHERE key=1", (index,))} == {"BINARY"}
    assert store.memory.exact_fact("owner", "What is the deploy target?").value is None


def test_response_cache_is_reused_and_cannot_be_inspected_across_sessions(monkeypatch, tmp_path):
    monkeypatch.setenv("RUNTIME_PROVIDER_CONFIG_PATH", str(tmp_path / "providers.json"))
    monkeypatch.setenv("PROVIDER_EXECUTION_MODE", "AUTOMATIC")
    monkeypatch.setenv("ENVIRONMENT", "development")
    calls = []

    async def inventory(self):
        return {"llama3.2:3b": {"digest": "fixture"}}

    async def generate(self, prompt):
        calls.append(prompt)
        return f"Private answer {len(calls)}"

    monkeypatch.setattr(OllamaProvider, "inventory", inventory)
    monkeypatch.setattr(OllamaProvider, "generate_response", generate)
    app = create_app()
    visitor, first, other = browser(app), admin_client(app), admin_client(app)
    payload = {"message": "Explain why glaciers move"}
    for client in (visitor, first):
        miss = client.post("/chat", json=payload).json()["orion_insight"]
        hit = client.post("/chat", json=payload).json()["orion_insight"]
        assert miss["response_cache_misses"] == 1
        assert hit["response_cache_hits"] == 1 and not hit["used_llm"]
    assert len(calls) == 2
    assert visitor.get("/cache/entries").status_code == 403
    assert [entry["value"] for entry in first.get("/cache/entries").json()] == ["Private answer 2"]
    assert other.get("/cache/entries").json() == []
    assert other.delete("/cache").status_code == 200
    assert len(first.get("/cache/entries").json()) == 1
    with closing(app.state.sessions.connect()) as db:
        assert db.execute("SELECT count(*) FROM chat_turn").fetchone() == (4,)
        assert db.execute("SELECT count(*) FROM memory_point").fetchone() == (0,)
    resumed = browser(create_app())
    resumed.cookies.update(first.cookies)
    assert resumed.get("/cache/entries").json() == []
    assert len(resumed.get("/history").json()) == 2


def test_review_selective_save_and_direct_answer(monkeypatch):
    async def offline(self):
        return {}

    monkeypatch.setattr(OllamaProvider, "inventory", offline)
    app = create_app()
    a, b = browser(app), browser(app)
    draft = {"conversation_id": "a" * 32}
    a.post("/chat", json={**draft, "message": "Fact: Launch color = amber\nFact: Launch city = Delhi"}).raise_for_status()
    review = a.post("/history/review", json=draft).json()
    assert len(review["points"]) == 2 and a.get("/memory/items").json() == []
    assert b.post("/history/review", json=draft).status_code == 404
    save = {**draft, "revision": review["revision"], "selected": {0: "Launch color = gold"}}
    assert b.post("/history/save", json=save).status_code == 409
    a.post("/history/save", json=save).raise_for_status()
    assert a.post("/history/save", json=save).status_code == 409
    assert len(a.get("/memory/items").json()) == 1 and b.get("/memory/items").json() == []
    answer = a.post("/chat", json={**draft, "message": "What is the launch color?"}).json()
    assert answer["response"] == "gold"
    assert answer["orion_insight"]["execution_method"] == "MEMORY"
    assert answer["orion_insight"]["actual_tokens"] == {"prompt_eval_count": 0, "eval_count": 0}
