"""Purpose: verify LLM response caching behavior."""

import asyncio

import pytest

from app.core.config import Settings
from app.infrastructure.llm.config_manager import ProviderConfigManager
from app.interfaces.http import dependencies
from app.decision_engine.handlers.llm_handler import LLMHandler
from app.infrastructure.cache.in_memory_cache import InMemoryCache


class FakeChatService:
    """Fake chat service that records provider calls."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    async def send_message(self, message: str) -> str:
        """Return a deterministic fake LLM response."""
        self.calls.append(message)
        return "fake cached llm response"


def test_llm_handler_reuses_cached_response_for_normalized_prompt() -> None:
    """Equivalent LLM prompts should hit cache after the first successful response."""
    cache = InMemoryCache(ttl_seconds=86400)
    fake_chat_service = FakeChatService()
    handler = LLMHandler(
        chat_service_factory=lambda: fake_chat_service,
        provider_name_factory=lambda: "Groq",
        cache_provider=cache,
    )

    first_response = asyncio.run(handler.handle("Explain recursion"))
    second_response = asyncio.run(handler.handle("  Explain   Recursion.  "))
    stats = asyncio.run(cache.stats())

    assert first_response == "fake cached llm response"
    assert second_response == "fake cached llm response"
    assert fake_chat_service.calls == ["Explain recursion"]
    assert handler.last_cache_status == "Hit"
    assert handler.last_provider == "Cache"
    assert handler.last_used_llm is False
    assert stats.hits == 1
    assert stats.misses == 1
    assert stats.entries == 1
    assert stats.llm_calls == 1
    assert stats.estimated_api_calls_saved == 1


@pytest.mark.parametrize(("left", "right"), [
    ("Print 'Hello'", "Print 'hello'"),
    ("Explain\nrecursion", "Explain recursion"),
    ("Explain recursion?", "Explain recursion."),
    ("def f():\n    return 1", "def f():\nreturn 1"),
])
def test_distinct_prompts_do_not_collide(left, right):
    cache = InMemoryCache()
    service = FakeChatService()
    handler = LLMHandler(lambda: service, lambda: "Groq", cache)

    async def scenario():
        await handler.handle(left)
        await handler.handle(right)

    asyncio.run(scenario())
    assert service.calls == [left, right]


def test_admin_cache_is_scoped_to_session_and_configuration(monkeypatch, tmp_path):
    provider = ProviderConfigManager(Settings(llm_provider="groq"), config_path=tmp_path / "runtime.json")
    provider.update_api_key("groq", "test-first-credential")
    cache = InMemoryCache()
    service = FakeChatService()
    monkeypatch.setattr(dependencies, "get_chat_service", lambda *_: service)
    monkeypatch.setattr(dependencies, "get_provider_config_manager", lambda: provider)
    monkeypatch.setattr(dependencies, "mark_provider_online", lambda *_: None)

    async def scenario():
        first = dependencies._admin_llm_handler("session-a", cache)
        await first.handle("Explain recursion")
        await dependencies._admin_llm_handler("session-a", cache).handle("  Explain   Recursion.  ")
        assert len(service.calls) == 1
        await dependencies._admin_llm_handler("session-b", cache).handle("Explain recursion")
        assert len(service.calls) == 2
        provider.update_model("groq", "alternate-model")
        await first.handle("Explain recursion")
        assert len(service.calls) == 3
        provider.update_base_url("groq", "https://example.test")
        await first.handle("Explain recursion")
        assert len(service.calls) == 4
        provider.update_api_key("groq", "test-second-credential")
        await first.handle("Explain recursion")
        assert len(service.calls) == 5
        assert all(len(entry.key) == 64 for entry in await cache.entries())

    asyncio.run(scenario())


def test_cache_partitions_expire_on_role_rotation():
    from app.infrastructure.cache.session_cache import SessionCaches

    async def scenario():
        caches = SessionCaches(600)
        visitor = caches.get("session", False)
        await visitor.set("same-key", "visitor data")
        assert await caches.get("session", True).get("same-key") is None
        assert await caches.get("other", False).get("same-key") is None
        assert await caches.get("session", False).get("same-key") == "visitor data"
        caches.discard("session", False)
        assert await caches.get("session", False).get("same-key") is None

    asyncio.run(scenario())
