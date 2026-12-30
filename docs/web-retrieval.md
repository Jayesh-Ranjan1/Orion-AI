# Web retrieval

**Release status: deferred.** Automatic live search is unavailable in the
standard release setup. The SearXNG adapter below is experimental and optional.

## Default setup: no search service required

Orion runs without Docker, SearXNG, or any Google credentials. Leave
`SEARXNG_URL` unset to keep external retrieval off. Supported calculations
still use CRE; eligible AUTO language requests use the configured local
Ollama policy.

## Google Search availability

No Google provider is configured. Google's [Custom Search JSON API](https://developers.google.com/custom-search/v1/overview)
is closed to new customers. Existing customers need an API key and a
Programmable Search Engine ID and have 100 free requests per day until the
announced January 1, 2027 discontinuation. [Vertex AI site search](https://cloud.google.com/use-cases/site-search)
is a priced site-index product, not a free general-web replacement.
[Gemini search grounding](https://ai.google.dev/gemini-api/docs/google-search)
requires model inference rather than directly returning organic results.

For a manual lookup, open [Google Search](https://www.google.com/) and enter a
public query yourself. Orion does not send the prompt, read the browser
session, or present the manual lookup as a retrieved source.

## Optional SearXNG setup

To enable web retrieval, run your own SearXNG instance on loopback,
enable JSON in its search formats, and set `SEARXNG_URL=http://127.0.0.1:8080`.
Restart the backend. AUTO users can ask a short standalone question such as
`Who discovered penicillin?` or explicitly ask `Search the web for Apollo landing`.
SearXNG forwards eligible questions to its configured upstream engines. Orion
does not send chat history. Do not submit personal or confidential data; the
conservative text filter is not a guarantee of anonymization.

On Windows, install [Docker Desktop with WSL 2](https://docs.docker.com/desktop/setup/install/windows-install/),
start Linux containers, and check `docker version`. Follow the [SearXNG container guide](https://docs.searxng.org/admin/installation-docker.html),
but publish the port as `127.0.0.1:8080:8080`. In the instance's settings
enable `search.formats` with both `html` and `json`. Restart the container
and confirm the loopback endpoint before enabling Orion's `SEARXNG_URL`.
In Mission Control, open Decision Process after a factual query; check the
source, retrieval timestamp and zero-token count. The timestamp records
retrieval, not publication, and is retained on cache hits.

Set `WEB_TRUSTED_DOMAINS` to comma-separated exact source hostnames to allow
short attributed excerpts. Other relevant hits are shown as links. Orion never
downloads destination pages or sends retrieved content to an inference provider.
If retrieval fails, existing local AUTO routing applies; a local model is not
a live source. MANUAL and LOCAL_ONLY behavior remain unchanged.

Model inventory is cached for ten seconds. Policy saves and provider errors
invalidate it; policy edits rebuild the role/category choices on next use.
Actual generation still validates the selected model and digest. The lookup
benchmark is in `tests/test_web_retrieval.py`; it does not measure network,
model loading, inference, or full request routing.
