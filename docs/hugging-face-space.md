# Hosting and inference

**Hosting** is where Orion's FastAPI backend and React frontend run. The
supported setup runs Orion locally. A future hosted deployment would need
its own access controls, storage, and operational review. Hosting is not a
setting in Dynamic Provider Switching.

**Inference** is where Orion sends language-model requests. The supported
providers are Ollama, Gemini, and Groq. Ollama stays available for
offline execution. AUTO still uses the existing local model policy.

The private Hugging Face Space is separate experimental infrastructure. Its
Gradio adapter and transport tests are retained, but the running app does not
register the adapter, load its credentials as provider settings, or expose
it to test, switch, or chat requests. An old Hugging Face or Grok selection is treated
as local AUTO without rewriting the saved configuration at startup.

No Space, visibility, billing, or deployment settings changed.
