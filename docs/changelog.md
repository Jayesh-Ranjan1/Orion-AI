# Changelog

Purpose: record notable project changes over time.

## Sprint 9.18C

- Removed the Grok integration. Legacy Grok selections resolve to Ollama AUTO;
  saved conversations and historical Mission Reports are not rewritten.

## 0.1.0

- Initialized the Orion AI project skeleton.

## 0.2.0

- Added FastAPI health and chat endpoints.
- Added environment loading, logging, error handling, and isolated OpenAI LLM provider integration.

## 0.2.1

- Refactored LLM integration into a provider-agnostic architecture.
- Moved the concrete implementation to `GrokProvider`.
- Added a base provider interface and provider factory structure for future LLM providers.

## 0.3.0

- Added Decision Engine Version 1.
- Routed `POST /chat` through the Decision Engine.
- Added local greeting and calculator handlers before LLM fallback.

## 0.4.0

- Fixed eager LLM provider construction so local requests do not require an API key.
- Added Orion Insight metadata to successful chat responses.
- Improved Decision Engine logging and friendly LLM error responses.

## 0.5.0

- Added the Mission Control React frontend.
- Added frontend API service integration with POST /chat.
- Added Mission Report rendering for orion_insight metadata.
- Added provider/offline error presentation in the interface.

## 0.5.5

- Added Gemini provider support alongside Grok.
- Added GET /provider/status for Mission Control.
- Updated Mission Control provider badge to read provider status.
- Added staged relay launch animation and input polish.
- Preserved existing Mission Control visual identity.
## 0.6.0

- Added natural-language calculator routing for arithmetic requests inside ordinary sentences.
- Added Local Knowledge Handler for common Orion and Mission Control questions.
- Added a cache provider port to prepare for future caching without implementing cache behavior yet.
- Updated Mission Report execution badges for local and provider-backed responses.
- Expanded backend tests for local-first routing, math extraction, and local knowledge.
## 0.7.0

- Added an in-memory TTL cache for successful LLM responses only.
- Added prompt normalization for equivalent LLM cache keys.
- Added cache analytics and management endpoints.
- Extended Orion Insight and Mission Report with cache status, response source, cache lookup time, and provider time.
- Preserved local-first routing so greetings, calculator, and local knowledge never touch cache or providers.
## 0.7.5

- Added Groq Cloud as a first-class LLM provider.
- Made Groq the default provider through `LLM_PROVIDER=groq`.
- Preserved Gemini and xAI Grok provider switching through `.env` only.
- Added Groq provider status, error handling, and provider tests.
- Updated Mission Control provider labels for Groq status and Mission Report display.
## 1.0.0

- Added runtime LLM provider configuration for Gemini, Groq, and xAI/Grok.
- Added safe Developer Mode endpoints for provider config, provider tests, and provider switching.
- Persisted runtime provider selection without storing plaintext API keys.
- Added Settings-based Developer Mode controls for testing and activating providers without restarting Orion.
- Improved provider status states, masking, and friendly provider operation errors.

