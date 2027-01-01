"""Purpose: forward general requests to ChatService without knowing providers."""

from collections.abc import Callable
from hashlib import sha256
import json
from time import perf_counter

from app.application.ports.cache import CacheProvider
from app.application.services.chat_service import ChatService
from app.core.memory import sensitive_text


class LLMHandler:
    """Handler for requests that need an AI-generated answer."""

    calls_llm = True

    def __init__(
        self,
        chat_service_factory: Callable[..., ChatService],
        provider_name_factory: Callable[..., str],
        cache_provider: CacheProvider,
        provider_success_callback: Callable[[str | None, int], None] | None = None,
        provider_failure_callback: Callable[[str | None, Exception], None] | None = None,
        cache_scope: Callable[[str | None], str] | None = None,
    ) -> None:
        self._chat_service_factory = chat_service_factory
        self._provider_name_factory = provider_name_factory
        self._cache_provider = cache_provider
        self._provider_success_callback = provider_success_callback
        self._provider_failure_callback = provider_failure_callback
        self._cache_scope = cache_scope
        self._reset_execution_metadata()

    @property
    def provider_name(self) -> str:
        """Return the active provider display name without creating a provider client."""
        return self._provider_name(None)

    async def handle(self, message: str, provider: str | None = None, *, use_cache: bool = True) -> str:
        """Return cached LLM output when available, otherwise call a provider."""
        self._reset_execution_metadata(provider)
        active_provider = self._provider_name(provider)
        cache_key = None
        if use_cache and not sensitive_text(message):
            scope = self._cache_scope(provider) if self._cache_scope else active_provider
            prompt = self._cache_provider.normalize_key(message)
            # Serialize fields separately and make the storage key opaque.
            cache_key = sha256(json.dumps([scope, prompt]).encode()).hexdigest()

            lookup_start = perf_counter()
            cached_response = await self._cache_provider.get(cache_key)
            self.last_cache_lookup_time_ms = self._elapsed_ms(lookup_start)
            if cached_response is not None:
                self.last_cache_status = "Hit"
                self.last_provider = "Cache"
                self.last_response_source = "Cache"
                self.last_used_llm = False
                return cached_response
            self.last_cache_status = "Miss"
        self.last_provider = active_provider
        self.last_response_source = active_provider
        self.last_used_llm = True

        provider_start = perf_counter()
        try:
            chat_service = self._chat_service(provider)
            response = await chat_service.send_message(message)
        except Exception as exc:
            self.last_provider_time_ms = self._elapsed_ms(provider_start)
            if self._provider_failure_callback is not None:
                self._provider_failure_callback(provider, exc)
            raise
        self.last_provider_time_ms = self._elapsed_ms(provider_start)

        if self._provider_success_callback is not None:
            self._provider_success_callback(provider, self.last_provider_time_ms)

        if cache_key is not None and response.strip() and not sensitive_text(response):
            await self._cache_provider.set(cache_key, response)
            self._cache_provider.record_llm_call(self.last_provider_time_ms)

        return response

    def _chat_service(self, provider: str | None) -> ChatService:
        """Create a chat service, supporting old no-argument factories."""
        try:
            return self._chat_service_factory(provider)
        except TypeError:
            return self._chat_service_factory()

    def _provider_name(self, provider: str | None) -> str:
        """Resolve provider display name, supporting old no-argument factories."""
        try:
            return self._provider_name_factory(provider)
        except TypeError:
            return self._provider_name_factory()

    def _reset_execution_metadata(self, provider: str | None = None) -> None:
        """Reset request-scoped metadata read later by the Decision Engine."""
        self.last_cache_status = "Bypassed"
        self.last_response_source = self._provider_name(provider) if hasattr(self, "_provider_name_factory") else "Configured Provider"
        self.last_provider = self.last_response_source
        self.last_used_llm = True
        self.last_cache_lookup_time_ms = 0
        self.last_provider_time_ms = 0

    def _elapsed_ms(self, start_time: float) -> int:
        """Return elapsed milliseconds."""
        return round((perf_counter() - start_time) * 1000)
