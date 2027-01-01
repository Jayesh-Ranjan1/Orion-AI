"""Purpose: provide a replaceable in-memory cache for successful LLM responses."""

from dataclasses import dataclass
from datetime import UTC, datetime
import re
from time import perf_counter, time

from app.application.ports.cache import CacheEntryView, CacheStats


@dataclass
class _CacheEntry:
    """Internal cache entry with expiration metadata."""

    value: str
    created_at: float
    expires_at: float


class InMemoryCache:
    """TTL-based in-memory cache that can later be replaced by Redis."""

    def __init__(self, ttl_seconds: int = 86400, max_entries: int = 128) -> None:
        self._ttl_seconds = ttl_seconds
        self._max_entries = max_entries
        self._entries: dict[str, _CacheEntry] = {}
        self._hits = 0
        self._misses = 0
        self._llm_calls = 0
        self._cache_response_time_total_ms = 0
        self._llm_response_time_total_ms = 0

    @property
    def ttl_seconds(self) -> int:
        """Return the configured TTL in seconds."""
        return self._ttl_seconds

    async def get(self, key: str) -> str | None:
        """Return a cached response when the normalized key exists and is fresh."""
        start_time = perf_counter()
        normalized_key = self.normalize_key(key)
        entry = self._entries.get(normalized_key)

        if entry is None or self._is_expired(entry):
            if entry is not None:
                self._entries.pop(normalized_key, None)
            self._misses += 1
            return None

        self._hits += 1
        self._cache_response_time_total_ms += self._elapsed_ms(start_time)
        return entry.value

    async def set(self, key: str, value: str) -> None:
        """Store a successful LLM response under the normalized prompt key."""
        normalized_key = self.normalize_key(key)
        created_at = time()
        self._entries.pop(normalized_key, None)
        if len(self._entries) >= self._max_entries:
            self._purge_expired()
        if len(self._entries) >= self._max_entries:
            self._entries.pop(next(iter(self._entries)))
        self._entries[normalized_key] = _CacheEntry(
            value=value,
            created_at=created_at,
            expires_at=created_at + self._ttl_seconds,
        )

    async def delete(self, key: str) -> bool:
        """Delete one cache entry by normalized prompt key."""
        normalized_key = self.normalize_key(key)
        return self._entries.pop(normalized_key, None) is not None

    async def clear(self) -> None:
        """Clear all cache entries and analytics counters."""
        self._entries.clear()
        self._hits = 0
        self._misses = 0
        self._llm_calls = 0
        self._cache_response_time_total_ms = 0
        self._llm_response_time_total_ms = 0

    async def entries(self) -> list[CacheEntryView]:
        """Return non-expired cache entries for development inspection."""
        self._purge_expired()
        now = time()
        return [
            CacheEntryView(
                key=key,
                value=entry.value,
                created_at=self._to_iso(entry.created_at),
                expires_at=self._to_iso(entry.expires_at),
                ttl_remaining_seconds=max(0, round(entry.expires_at - now)),
            )
            for key, entry in self._entries.items()
        ]

    async def stats(self) -> CacheStats:
        """Return cache analytics for Mission Control and diagnostics."""
        self._purge_expired()
        return CacheStats(
            hits=self._hits,
            misses=self._misses,
            entries=len(self._entries),
            ttl_seconds=self._ttl_seconds,
            estimated_api_calls_saved=self._hits,
            llm_calls=self._llm_calls,
            average_cache_response_time_ms=self._average(self._cache_response_time_total_ms, self._hits),
            average_llm_response_time_ms=self._average(self._llm_response_time_total_ms, self._llm_calls),
        )

    def normalize_key(self, key: str) -> str:
        """Normalize a prompt so equivalent phrasing maps to the same cache key."""
        # Keep code, literals, multiline context and other ambiguous inputs exact.
        candidate = key.strip(" \t")
        if re.fullmatch(r"(?i:explain)[ \t]+[A-Za-z]+\.?", candidate):
            return re.sub(r"[ \t]+", " ", candidate).lower().removesuffix(".")
        return key

    def record_llm_call(self, response_time_ms: int) -> None:
        """Record provider timing for cache analytics."""
        self._llm_calls += 1
        self._llm_response_time_total_ms += response_time_ms

    def _purge_expired(self) -> None:
        """Remove expired entries."""
        expired_keys = [key for key, entry in self._entries.items() if self._is_expired(entry)]
        for key in expired_keys:
            self._entries.pop(key, None)

    def _is_expired(self, entry: _CacheEntry) -> bool:
        """Return whether an entry has passed its TTL."""
        return entry.expires_at <= time()

    def _elapsed_ms(self, start_time: float) -> int:
        """Return elapsed milliseconds."""
        return round((perf_counter() - start_time) * 1000)

    def _average(self, total: int, count: int) -> int:
        """Return a rounded average or zero when no samples exist."""
        if count == 0:
            return 0

        return round(total / count)

    def _to_iso(self, timestamp: float) -> str:
        """Return an ISO-8601 UTC timestamp."""
        return datetime.fromtimestamp(timestamp, UTC).isoformat()
