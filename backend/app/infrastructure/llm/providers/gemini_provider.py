"""Purpose: implement the Gemini LLM provider adapter."""

import logging
from typing import Any
from urllib.parse import quote

import httpx

from app.core.errors import LLMConfigurationError, LLMProviderDiagnosticError, ProviderFailure
from app.infrastructure.llm.provider import BaseLLMProvider

logger = logging.getLogger(__name__)

_HTTP_FAILURES = {
    400: ProviderFailure.INVALID_REQUEST,
    401: ProviderFailure.INVALID_CREDENTIALS,
    403: ProviderFailure.PERMISSION_DENIED,
    404: ProviderFailure.MODEL_UNAVAILABLE,
    429: ProviderFailure.RATE_LIMITED,
}


def _http_failure(response: httpx.Response) -> ProviderFailure:
    """Classify HTTP errors without retaining the upstream message."""
    if response.status_code in (400, 403):
        try:
            error = response.json().get("error", {})
            if any(
                detail.get("reason") in ("API_KEY_INVALID", "API_KEY_EXPIRED")
                for detail in error.get("details", [])
                if isinstance(detail, dict)
            ):
                return ProviderFailure.INVALID_CREDENTIALS
        except (ValueError, AttributeError, TypeError):
            pass
    return _HTTP_FAILURES.get(response.status_code, ProviderFailure.REQUEST_FAILED)


class GeminiProvider(BaseLLMProvider):
    """Gemini-backed implementation of the LLM provider contract."""

    def __init__(self, api_key: str | None, model: str) -> None:
        if not api_key:
            raise LLMConfigurationError("GEMINI_API_KEY is required for the Gemini provider.")

        self._api_key = api_key
        self._model = model
        self._base_url = "https://generativelanguage.googleapis.com/v1beta"

    async def generate_response(self, message: str) -> str:
        """Generate a response using Gemini's generateContent API."""
        model_path = f"models/{quote(self._model.removeprefix('models/'), safe='')}"
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": message}],
                }
            ]
        }

        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    f"{self._base_url}/{model_path}:generateContent",
                    json=payload,
                    headers={"x-goog-api-key": self._api_key},
                )
                response.raise_for_status()

        except httpx.TimeoutException:
            raise LLMProviderDiagnosticError(ProviderFailure.TIMEOUT) from None

        except httpx.HTTPStatusError as exc:
            failure = _http_failure(exc.response)
            logger.warning("Gemini returned HTTP %s (%s).", exc.response.status_code, failure.name)
            raise LLMProviderDiagnosticError(failure) from None

        except (httpx.NetworkError, httpx.ProxyError):
            raise LLMProviderDiagnosticError(ProviderFailure.NETWORK_UNAVAILABLE) from None
        except httpx.HTTPError:
            raise LLMProviderDiagnosticError(ProviderFailure.REQUEST_FAILED) from None

        try:
            return self._extract_text(response.json())
        except (ValueError, KeyError, IndexError, TypeError):
            raise LLMProviderDiagnosticError(ProviderFailure.REQUEST_FAILED) from None

    def _extract_text(self, data: dict[str, Any]) -> str:
        """Extract assistant text from a Gemini generateContent response."""
        parts = data["candidates"][0]["content"]["parts"]
        text_parts = [part.get("text", "") for part in parts if isinstance(part, dict)]
        content = "".join(text_parts).strip()

        if not content:
            raise LLMProviderDiagnosticError(ProviderFailure.REQUEST_FAILED)

        return content
