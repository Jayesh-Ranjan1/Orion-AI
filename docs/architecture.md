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
The registered providers are Ollama, Gemini and Groq. Removed Grok selections
from environment or saved runtime configuration resolve to local Ollama AUTO.
This migration does not rewrite conversation history or historical reports.
Hugging Face remains disabled experimental infrastructure.

SQLite stores sessions, original turns and derived memory separately. Memory is
off by default; it is extracted from explicit user statements and looked up
through a session-scoped term index. Only local AUTO receives bounded evidence.
Session rotation revokes access to prior role data. The in-memory LLM cache uses
scoped keys; memory-enabled execution does not populate the shared cache.
See [memory](memory.md) for retention and deletion behavior.
See [storage](storage.md) for the logical layers, schema and recovery procedures.
See [context optimization](context-optimization.md) for local prompt selection,
model budgets, cache policy, and benchmark results.

Conversation records group turns and Mission Reports by ID. History is saved
automatically; Memory Vault writes require a separate reviewed action.
The indexed vault ranks exact fields, normalized terms and recency, and
constrains explicit project references. Deleted conversations retain no
transcript payload; approved memory is managed separately.

Mission Reports expose measured execution metadata where available, with
sanitized visitor timelines. Web Intelligence is deferred: the experimental
SearXNG adapter is off by default and no automatic live search is available in
the standard release configuration.
