# Cache

Purpose: document Orion's LLM response cache strategy.

Sprint 7 adds an in-memory cache for successful LLM responses only. Greeting, Calculator, and Local Knowledge responses bypass cache entirely.

## Policy

- Cache only successful LLM responses.
- Do not cache local responses.
- Do not cache provider errors, missing API key errors, timeouts, or empty responses.
- Normalize prompts before lookup: lowercase, trim, collapse whitespace, and remove trailing punctuation.
- Default TTL: 24 hours.

## Analytics

The cache tracks hits, misses, active entries, LLM calls, estimated API calls saved, average cache response time, and average LLM response time.

## API

- `GET /cache/stats`: cache analytics.
- `GET /cache/entries`: development-only cache entry inspection.
- `DELETE /cache`: clear all entries and counters.
- `DELETE /cache/{key}`: delete one entry by raw or normalized key.

## Future Redis Migration

Replace `InMemoryCache` with a Redis-backed class that implements `CacheProvider`. The Decision Engine and `LLMHandler` should not need routing changes because they depend on the cache port, not the concrete implementation.