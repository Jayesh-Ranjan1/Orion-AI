# Private Hugging Face inference

Default development remains local. The administrator may explicitly opt in to
the existing private `Darksoul144/Orion-AI` Space in MANUAL mode. Visitor AUTO,
administrator AUTO, and stored memory do not use this provider. The active
request and any HRE-computed subtask context are sent to the Space on a cloud
call; do not submit sensitive requests in this mode.

1. Check **View API** in the authenticated Space. The adapter expects modern
   Gradio's `/gradio_api/call/<api_name>` with one string input and a first
   output that is text. A second output may be a dictionary with integer
   `input_tokens` and `output_tokens`. Use a dedicated bounded text endpoint;
   do not point Orion at an incompatible Chatbot/history signature.
2. Configure `HF_SPACE_API_NAME` (the API name without a slash) and a
   fine-grained read-access `HF_TOKEN` in the private backend environment.
   Never paste it into Mission Control, a URL, source control or chat.
3. Restart Orion and use Settings / Developer Mode to test Hugging Face,
   then, only if desired, activate it in MANUAL. Both test and activation
   generate a small probe, so use only when you have confirmed quota and
   no paid overage. Ollama remains available for offline use.

Orion pins the Space origin and Granite model label; the actual model loaded
by that endpoint is the Space owner's responsibility. Orion authenticates both
the enqueue and SSE requests, follows no redirects and never retries jobs.
Each backend process allows one Space call at a time, with a 70-second budget
including queue wait. Timeouts do not guarantee upstream cancellation.
No billing or hardware upgrades
are requested by the adapter, but hosting or paid overage already configured
on the account is outside Orion's control. Token counts are unknown unless
the endpoint returns them; round-trip timing includes queue and transport.

## Hosting assessment

Keep the existing Gradio ZeroGPU Space as the inference service and Orion on
loopback. ZeroGPU is a Gradio hardware feature, not a drop-in host for Orion's
FastAPI app. A separate Docker Space could build React and serve its assets
and FastAPI from one origin on the Space port without replacing React. That
would require reviewed host/cookie configuration, persistent storage and
deployment approval. Do not assume a free Docker compute entitlement exists.

Private Spaces restrict the running app to authorized Hub users; Orion admin
permissions are a separate boundary. Preserve both, and never expose the Hub
token to React. Default Space disk is ephemeral: do not migrate SQLite history
or memory without durable storage, protected backups and a retention plan.
Do not expose local Ollama publicly to reach it from Spaces.

See [Spaces API and account quotas](https://huggingface.co/docs/hub/spaces-api-endpoints),
[Spaces compute and visibility](https://huggingface.co/docs/hub/spaces-overview),
[ZeroGPU](https://huggingface.co/docs/hub/spaces-zerogpu) and
[Gradio HTTP protocol](https://www.gradio.app/guides/querying-gradio-apps-with-curl).
No live deployment or authenticated generation was verified without a token.
