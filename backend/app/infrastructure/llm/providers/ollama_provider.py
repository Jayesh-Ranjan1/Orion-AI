"""Loopback-only inference through a locally installed Ollama model."""

import asyncio
from urllib.parse import urlsplit

import httpx

from app.core.errors import LLMConfigurationError, LLMProviderDiagnosticError, ProviderFailure
from app.core.context_optimization import model_budget
from app.infrastructure.llm.provider import BaseLLMProvider

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
_generation_slot = asyncio.Semaphore(1)


class OllamaProvider(BaseLLMProvider):
    """Discover installed local models and run bounded, serialized inference."""

    def __init__(self, model: str, base_url: str = DEFAULT_OLLAMA_URL, *, expected_digest: str | None = None) -> None:
        try:
            url = urlsplit(base_url)
            port = url.port
        except ValueError:
            raise LLMConfigurationError("Ollama requires a loopback HTTP endpoint.") from None
        if (
            url.scheme != "http" or url.hostname not in {"127.0.0.1", "::1", "localhost"}
            or url.username is not None or url.password is not None
            or url.path not in ("", "/") or url.query or url.fragment
        ):
            raise LLMConfigurationError("Ollama requires a loopback HTTP endpoint.")
        # Use a literal address even when the configured alias is localhost.
        host = "[::1]" if url.hostname == "::1" else "127.0.0.1"
        self._base_url = f"http://{host}:{port if port is not None else 11434}"
        self._model = model
        self._expected_digest = expected_digest
        self.usage: dict[str, int] = {}

    async def discover_models(self) -> list[str]:
        """List eligible models reported by the local Ollama server."""
        async with self._client() as client:
            return sorted(await self._models(client))

    async def inventory(self) -> dict[str, dict]:
        """Return local tags with declared disk size and parameter metadata, not RAM estimates."""
        async with self._client() as client:
            return await self._models(client)

    async def generate_response(self, message: str) -> str:
        """Generate a bounded chat response without downloading or invoking cloud models."""
        try:
            async with asyncio.timeout(120), _generation_slot, self._client() as client:
                models = await self._models(client)
                if not models:
                    raise LLMProviderDiagnosticError(ProviderFailure.NO_LOCAL_MODELS)
                model = self._model
                if model not in models and ":" not in model.rsplit("/", 1)[-1]:
                    model = f"{model}:latest"
                if model not in models:
                    raise LLMProviderDiagnosticError(ProviderFailure.LOCAL_MODEL_MISSING)
                if self._expected_digest and models[model]["digest"] != self._expected_digest:
                    raise LLMProviderDiagnosticError(ProviderFailure.LOCAL_MODEL_MISSING)
                info = await self._request(client, "POST", "/api/show", {"model": model})
                if info.get("remote_host") or info.get("remote_model"):
                    raise LLMProviderDiagnosticError(ProviderFailure.LOCAL_MODEL_MISSING)
                result = await self._request(client, "POST", "/api/chat", {
                    "model": model,
                    "messages": [{"role": "user", "content": message}],
                    "stream": False,
                    "options": {"num_ctx": model_budget(model).window, "num_predict": model_budget(model).reply_tokens},
                })
        except TimeoutError:
            raise LLMProviderDiagnosticError(ProviderFailure.TIMEOUT) from None
        answer = result.get("message")
        self.usage = {key: result[key] for key in ("prompt_eval_count", "eval_count") if type(result.get(key)) is int}
        text = answer.get("content") if isinstance(answer, dict) else None
        if not isinstance(text, str) or not text.strip():
            raise LLMProviderDiagnosticError(ProviderFailure.REQUEST_FAILED)
        return text.strip()

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=self._base_url, trust_env=False, follow_redirects=False,
                                 timeout=httpx.Timeout(110, connect=3))

    async def _models(self, client: httpx.AsyncClient) -> dict[str, dict]:
        data = await self._request(client, "GET", "/api/tags", timeout=5)
        models = data.get("models")
        if not isinstance(models, list):
            raise LLMProviderDiagnosticError(ProviderFailure.REQUEST_FAILED)
        inventory = {}
        for item in models:
            name = item.get("name") if isinstance(item, dict) else None
            if (isinstance(name, str) and name and "ollama.com" not in name.lower()
                and not name.lower().endswith((":cloud", "-cloud"))
                and not item.get("remote_host") and not item.get("remote_model")):
                details = item.get("details")
                inventory[name] = {
                    "digest": item.get("digest"),
                    "capabilities": [c for c in item["capabilities"] if isinstance(c, str)]
                    if isinstance(item.get("capabilities"), list) else [],
                    "size": item.get("size") if type(item.get("size")) is int else None,
                    "parameters": details.get("parameter_size") if isinstance(details, dict) else None,
                }
        return inventory

    async def _request(
        self, client: httpx.AsyncClient, method: str, path: str,
        payload: dict[str, object] | None = None, *, timeout: float = 110,
    ) -> dict[str, object]:
        try:
            response = await client.request(method, path, json=payload, timeout=httpx.Timeout(timeout, connect=3))
            response.raise_for_status()
            data = response.json()
        except httpx.TimeoutException:
            raise LLMProviderDiagnosticError(ProviderFailure.TIMEOUT) from None
        except httpx.NetworkError:
            raise LLMProviderDiagnosticError(ProviderFailure.OLLAMA_UNAVAILABLE) from None
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            message = exc.response.text.lower()
            if status == 507 or any(term in message for term in ("out of memory", "system memory", "not enough memory", "unable to allocate")):
                failure = ProviderFailure.INSUFFICIENT_RESOURCES
            elif status == 404 and path != "/api/tags":
                failure = ProviderFailure.LOCAL_MODEL_MISSING
            else:
                failure = ProviderFailure.REQUEST_FAILED
            raise LLMProviderDiagnosticError(failure) from None
        except (httpx.HTTPError, ValueError):
            raise LLMProviderDiagnosticError(ProviderFailure.REQUEST_FAILED) from None
        if not isinstance(data, dict):
            raise LLMProviderDiagnosticError(ProviderFailure.REQUEST_FAILED)
        return data
