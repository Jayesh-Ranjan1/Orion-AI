# Backend

Purpose: contains the FastAPI service for Orion AI.

The backend is organized around Clean Architecture boundaries:

- `app/domain`: core domain concepts, intentionally empty for now.
- `app/application`: use cases, services, and provider contracts.
- `app/infrastructure`: database, external services, and framework adapters.
- `app/interfaces`: HTTP request schemas, dependencies, and endpoint registration.
- `app/core`: shared configuration and framework setup.
- `tests`: backend tests.

Sprint 2 includes:

- `GET /health`
- `POST /chat`
- Grok as the first isolated LLM provider

Sprint 3 includes:

- Decision Engine routing for `POST /chat`
- Local greeting handling
- Local calculator handling
- LLM fallback through `ChatService`

No cache, memory, search, analytics, or router module has been implemented.

## LLM Provider Architecture

Purpose: keep provider-specific code out of application services and HTTP endpoints.

- `app/infrastructure/llm/provider.py`: base provider interface.
- `app/infrastructure/llm/factory.py`: returns the configured provider.
- `app/infrastructure/llm/providers/grok_provider.py`: current Grok implementation.

Future providers such as Gemini, OpenAI, Claude, and Ollama should be added under `providers/` and wired in the factory without changing `ChatService`.
