# API

Purpose: document backend API contracts.

## GET /health

Returns service health.

```json
{
  "status": "ok"
}
```

## GET /provider/status

Returns the provider selected by `LLM_PROVIDER` without making an LLM request.

```json
{
  "current_provider": "Groq",
  "configured": true,
  "connected": true,
  "model": "llama-3.1-8b-instant"
}
```

Supported providers:

- `LLM_PROVIDER=groq` with `GROQ_API_KEY`, `GROQ_MODEL`, `GROQ_BASE_URL`
- `LLM_PROVIDER=gemini` with `GEMINI_API_KEY`, `GEMINI_MODEL`
- `LLM_PROVIDER=grok` with `XAI_API_KEY`, `GROK_MODEL`, `GROK_BASE_URL`

## GET /cache/stats

Returns cache analytics.

## GET /cache/entries

Development-only endpoint for inspecting active cache entries.

## DELETE /cache

Clears all cache entries and analytics counters.

## DELETE /cache/{key}

Deletes one cache entry by raw or normalized key.

## POST /chat

Sends one message through the Decision Engine.

Local-first routing:

- Greetings return a local greeting response and bypass cache.
- Arithmetic, including natural-language math requests, returns a local calculator response and bypasses cache.
- Predefined Orion and Mission Control questions return local knowledge templates and bypass cache.
- General requests use cache before falling through to `ChatService` and the configured provider.