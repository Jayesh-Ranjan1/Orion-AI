"""Purpose: define cache contracts used by application services."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class CacheEntryView:
    """Serializable view of one cache entry for development inspection."""

    key: str
    value: str
    created_at: str
    expires_at: str
    ttl_remaining_seconds: int


@dataclass(frozen=True)
class CacheStats:
    """Cache analytics snapshot."""

    hits: int
    misses: int
    entries: int
    ttl_seconds: int
    estimated_api_calls_saved: int
    llm_calls: int
    average_cache_response_time_ms: int
    average_llm_response_time_ms: int


class CacheProvider(Protocol):
    """Interface for replaceable cache implementations."""

    async def get(self, key: str) -> str | None:
        """Return a cached value for a key when available."""

    async def set(self, key: str, value: str) -> None:
        """Store a value for future lookup."""

    async def delete(self, key: str) -> bool:
        """Delete one cached value."""

    async def clear(self) -> None:
        """Remove every cached value."""

    async def entries(self) -> list[CacheEntryView]:
        """Return cache entries for development inspection."""

    async def stats(self) -> CacheStats:
        """Return cache analytics."""

    def normalize_key(self, key: str) -> str:
        """Normalize a user prompt into a stable cache key."""

    def record_llm_call(self, response_time_ms: int) -> None:
        """Record provider response timing for analytics."""