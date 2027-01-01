# Cache

Purpose: document Orion's LLM response cache strategy.

The in-memory response cache is partitioned by browser session and role.
Greeting, CRE, Local Knowledge, and memory-enabled turns bypass response
caching. Visitor hits are possible only within the same visitor session.

## Policy

- Cache only successful LLM responses.
- Do not cache local responses.
- Do not cache provider errors, missing API key errors, timeouts, or empty responses.
- Only simple explanation prompts are normalized; code, literals, and ambiguous text remain exact.
- Default administrator TTL: 24 hours. Visitors use at most 60 seconds.
- Partitions and entries are bounded. Role rotation discards the previous partition.

## Analytics

The cache tracks hits, misses, active entries, LLM calls, estimated API calls saved, average cache response time, and average LLM response time.

## API

- `GET /cache/stats`: cache analytics.
- `GET /cache/entries`: development-only inspection of the administrator's own session.
- `DELETE /cache`: clear the caller's session entries and counters.
- `DELETE /cache/{key}`: delete one entry by raw or normalized key.

## Future Redis Migration

Replace `InMemoryCache` with a Redis-backed class that implements `CacheProvider`. The Decision Engine and `LLMHandler` should not need routing changes because they depend on the cache port, not the concrete implementation.
