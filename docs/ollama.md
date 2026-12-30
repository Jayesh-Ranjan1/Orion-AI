# Ollama local inference

Orion supports Ollama in Manual mode without an API key. Start the Windows
Ollama app (or run `ollama serve` if it is not already running). Keep it bound
to loopback. For daemon-level defense in depth, set `OLLAMA_NO_CLOUD=1` in
Ollama's environment and restart it. Orion does not change daemon settings.

From the repository root, start the backend in one PowerShell terminal:

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In another terminal from the repository root:

```powershell
Set-Location frontend
npm run dev
```

Open http://localhost:5173. In Settings, enable Developer Mode, select
Ollama, and choose a model from the installed-model list. Use **Test
Connection** to verify generation without changing the active provider.
Use **Apply Runtime Switch** to persist the choice. Send a prompt that
requires generation and check that the Mission Report identifies Ollama.

`GET /provider/ollama/models` lists eligible models from the daemon's
`/api/tags` endpoint. Before submitting a prompt, Orion checks installation
and model metadata and rejects cloud identifiers and remote aliases.
Orion never pulls or removes models. Inference is capped at 2,048 context
tokens and 256 output tokens, with a 120-second total budget per call and
one generation slot per backend process. Run one backend worker to keep
that limit across the application. No accelerator is assumed.
