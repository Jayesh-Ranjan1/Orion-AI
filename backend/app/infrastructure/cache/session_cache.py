"""Keep response payloads and diagnostics in bounded per-session partitions."""

from collections import OrderedDict

from app.infrastructure.cache.in_memory_cache import InMemoryCache


class SessionCaches:
    """Own the application's process-local cache partitions."""

    def __init__(self, admin_ttl: int, capacity: int = 128):
        self._ttl = admin_ttl
        self._capacity = capacity
        self._partitions: OrderedDict[tuple[str, bool], InMemoryCache] = OrderedDict()

    def get(self, owner: str, admin: bool) -> InMemoryCache:
        key = (owner, admin)
        cache = self._partitions.pop(key, None)
        if cache is None:
            cache = InMemoryCache(self._ttl if admin else min(60, self._ttl), max_entries=128)
        self._partitions[key] = cache
        if len(self._partitions) > self._capacity:
            self._partitions.popitem(last=False)
        return cache

    def discard(self, owner: str, admin: bool) -> None:
        self._partitions.pop((owner, admin), None)
