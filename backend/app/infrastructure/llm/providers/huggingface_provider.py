"""Authenticated, bounded Gradio inference for Orion's private ZeroGPU Space."""

import asyncio
import json
import re

import httpx

from app.core.errors import LLMConfigurationError, LLMProviderDiagnosticError, ProviderFailure
from app.infrastructure.llm.provider import BaseLLMProvider

SPACE_MODEL = "ibm-granite/granite-3.3-2b-instruct"
SPACE_ORIGIN = "https://darksoul144-orion-ai.hf.space"
_slot = asyncio.Semaphore(1)


class HuggingFaceProvider(BaseLLMProvider):
    """Call a server-configured named Gradio endpoint with one string input."""

    def __init__(self, token: str | None, endpoint: str | None):
        if not token or not re.fullmatch(r"hf_[A-Za-z0-9]+", token):
            raise LLMConfigurationError("Configure the server-side HF_TOKEN.")
        endpoint = (endpoint or "").strip().removeprefix("/")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", endpoint):
            raise LLMConfigurationError("Configure HF_SPACE_API_NAME using the Space's View API contract.")
        self._token = token
        self._path = f"/gradio_api/call/{endpoint}"
        self.usage: dict[str, int] = {}

    async def generate_response(self, message: str) -> str:
        if len(message.encode()) > 4000:
            raise LLMProviderDiagnosticError(ProviderFailure.INVALID_REQUEST)
        self.usage = {}
        try:
            async with asyncio.timeout(70), _slot, httpx.AsyncClient(
                base_url=SPACE_ORIGIN, headers={"Authorization": f"Bearer {self._token}"},
                trust_env=False, follow_redirects=False, timeout=httpx.Timeout(65, connect=5),
            ) as client:
                async with client.stream("POST", self._path, json={"data": [message]}) as reply:
                    self._check(reply)
                    data = json.loads(await self._bounded(reply, 4096))
                event_id = data.get("event_id") if isinstance(data, dict) else None
                if not isinstance(event_id, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", event_id):
                    raise LLMProviderDiagnosticError(ProviderFailure.REQUEST_FAILED)
                async with client.stream("GET", f"{self._path}/{event_id}") as reply:
                    self._check(reply)
                    if not reply.headers.get("content-type", "").startswith("text/event-stream"):
                        raise LLMProviderDiagnosticError(ProviderFailure.REQUEST_FAILED)
                    return await self._result(reply)
        except (TimeoutError, httpx.TimeoutException):
            raise LLMProviderDiagnosticError(ProviderFailure.TIMEOUT) from None
        except (httpx.HTTPError, ValueError):
            raise LLMProviderDiagnosticError(ProviderFailure.HF_UNAVAILABLE) from None

    @staticmethod
    def _check(reply: httpx.Response) -> None:
        if reply.is_success:
            return
        failure = {401: ProviderFailure.INVALID_CREDENTIALS, 403: ProviderFailure.PERMISSION_DENIED,
                   404: ProviderFailure.HF_ENDPOINT_MISSING, 400: ProviderFailure.INVALID_REQUEST,
                   422: ProviderFailure.INVALID_REQUEST, 429: ProviderFailure.RATE_LIMITED,
                   503: ProviderFailure.HF_UNAVAILABLE}.get(reply.status_code, ProviderFailure.REQUEST_FAILED)
        raise LLMProviderDiagnosticError(failure)

    @staticmethod
    async def _bounded(reply: httpx.Response, limit: int) -> bytes:
        data = bytearray()
        async for chunk in reply.aiter_bytes():
            data.extend(chunk)
            if len(data) > limit:
                raise LLMProviderDiagnosticError(ProviderFailure.REQUEST_FAILED)
        return bytes(data)

    async def _result(self, reply: httpx.Response) -> str:
        frame = bytearray()
        size = 0
        event = ""
        async for chunk in reply.aiter_bytes():
            size += len(chunk)
            if size > 256_000:
                break
            frame.extend(chunk)
            while (end := frame.find(b"\n")) >= 0:
                line = bytes(frame[:end]).rstrip(b"\r")
                del frame[:end + 1]
                if not line:
                    event = ""
                elif line.startswith(b"event:"):
                    event = line[6:].strip().decode("ascii", "replace")
                elif line.startswith(b"data:") and event == "error":
                    raw = line.lower()
                    failure = (ProviderFailure.RATE_LIMITED if b"quota" in raw or b"rate limit" in raw
                               else ProviderFailure.HF_QUEUE if b"queue" in raw
                               else ProviderFailure.REQUEST_FAILED)
                    raise LLMProviderDiagnosticError(failure)
                elif line.startswith(b"data:") and event == "complete":
                    data = json.loads(line[5:])
                    if isinstance(data, list) and data and isinstance(data[0], str) and data[0].strip():
                        if len(data) > 1 and isinstance(data[1], dict):
                            self.usage = {target: data[1][source] for source, target in (
                                ("input_tokens", "prompt_eval_count"), ("output_tokens", "eval_count"),
                            ) if type(data[1].get(source)) is int and 0 <= data[1][source]}
                        return data[0].strip()[:12000]
                    raise LLMProviderDiagnosticError(ProviderFailure.REQUEST_FAILED)
        raise LLMProviderDiagnosticError(ProviderFailure.REQUEST_FAILED)
