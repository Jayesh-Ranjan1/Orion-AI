# Orion AI

Orion is a local-first AI orchestration project with a FastAPI backend and a
React/TypeScript Mission Control interface. It runs supported math
deterministically and uses a local model for language tasks when needed.

## What works

- CRE handles arithmetic, scientific functions, supported symbolic algebra and
  matrix operations. HRE combines local computations with language tasks.
- Visitors use task-aware AUTO selection from approved, installed Ollama models.
  Administrators can configure model preferences and select providers manually.
  Optional cloud adapters are Gemini and Groq; they need separate credentials.
  Previous Grok selections resolve to Ollama AUTO; historical reports are unchanged.
- [Hosting and inference are separate](docs/hugging-face-space.md). A Space
  can host software or an inference service, but it is not an Orion provider
  selection. The experimental Hugging Face adapter is retained but disabled.
- SQLite automatically saves completed turns and their Mission Reports. Recents
  supports reopening, renaming and deleting conversations within the same
  authorized browser session. See [storage and migration](docs/storage.md).
- **Save to Memory** reviews deterministic suggestions and optional local
  Ollama suggestions. Only explicitly approved points enter the Memory Vault.
  Deleting a conversation does not delete its approved vault points.
- Local AUTO uses bounded, verbatim context selection for follow-ups and can
  answer supported saved facts without inference. Cloud providers do not receive
  saved vault context or prior transcript excerpts. See [context optimization](docs/context-optimization.md).
  Saved values preserve case; conflicting exact values prompt for clarification.
- Mission Reports show the execution method, provider, model, timeline, cache and
  memory activity, and measured timing and tokens when available.
- Web Intelligence is deferred for release. The optional SearXNG implementation
  is experimental and disabled by default; automatic live search is unavailable
  in the standard setup. No Google retrieval adapter ships.

## Run locally

Use Python 3.11+, Node.js 22.12+ and npm. For local generation install Ollama and
at least one supported model separately; Orion ships no model weights.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item backend/.env.example backend/.env
Set-Location backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In the private backend environment set `VISITOR_MODEL=gemma3:1b` or another
approved installed model. For plain HTTP loopback development only, use
`SESSION_COOKIE_SECURE=false`. Follow the [access guide](docs/visitor-access.md)
to provision an administrator. Never commit credentials or a password verifier.

From the repository root in a second terminal:

```powershell
Set-Location frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Open http://127.0.0.1:5173. Try a greeting, `2+2`, or a general question.
Open **Decision Process** to see the actual execution path.

[Architecture](docs/architecture.md) · [Ollama](docs/ollama.md) ·
[Routing](docs/local-model-routing.md) · [Memory](docs/memory.md) ·
[Release review and license notes](docs/release.md)

Keep all services on loopback. This is a source project, not a hardened public
deployment. SQLite history and backups are not encrypted at rest; do not enter
credentials in chat. Context selection reduced input tokens in a small synthetic
benchmark, not a general quality or savings guarantee.

## License

Orion is proprietary software, copyright (c) 2026 Jayesh Ranjan.
All rights reserved. Public source visibility does not grant permission to
reuse, modify, redistribute, or commercially exploit Orion without written
consent. See [LICENSE](LICENSE). Third-party components retain their own terms.
