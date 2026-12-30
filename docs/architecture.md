# Architecture

`frontend/` contains Mission Control, the same-origin HTTP client and the
Mission Report UI. `backend/app/interfaces/http/` owns the FastAPI interface,
session and role checks, request bounds and response filtering.

`POST /chat` passes through the Decision Engine. CRE evaluates supported
deterministic tasks; HRE plans local and language subtasks and merges results.
Greeting and project-knowledge handlers also answer locally. Provider adapters
are isolated behind ChatService and the provider layer.

Visitor AUTO selects only approved installed Ollama models. Administrator AUTO
uses the local index; MANUAL retains the saved provider configuration. Discovery
is cached briefly and the selected local model is checked before generation.
Runtime controls and provider configuration require an administrator session.

SQLite stores sessions, original turns and derived memory separately. Memory is
off by default; it is extracted from explicit user statements and looked up
through a session-scoped term index. Only local AUTO receives bounded evidence.
Session rotation revokes access to prior role data. The in-memory LLM cache uses
scoped keys; memory-enabled execution does not populate the shared cache.
See [memory](memory.md) for retention and deletion behavior.

Mission Reports expose measured execution metadata where available, with
sanitized visitor timelines. Web Intelligence is deferred: the experimental
SearXNG adapter is off by default and no automatic live search is available in
the standard release configuration.
