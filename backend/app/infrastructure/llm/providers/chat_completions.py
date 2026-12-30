"""Shared request and safe diagnostics for compatible chat completions APIs."""

import httpx

from app.core.errors import LLMProviderDiagnosticError, ProviderFailure


_STATUS_FAILURES = {
    400: ProviderFailure.INVALID_REQUEST,
    401: ProviderFailure.INVALID_CREDENTIALS,
    402: ProviderFailure.BILLING_RESTRICTED,
    403: ProviderFailure.PERMISSION_DENIED,
    404: ProviderFailure.MODEL_UNAVAILABLE,
    422: ProviderFailure.INVALID_REQUEST,
    429: ProviderFailure.RATE_LIMITED,
}


def _classify(response: httpx.Response) -> ProviderFailure:
    status = response.status_code
    if status in (400, 403, 429):
        try:
            error = response.json().get("error")
            details = error if isinstance(error, dict) else {}
            code = details.get("code")
            if status == 400 and code in ("model_not_found", "model_decommissioned"):
                return ProviderFailure.MODEL_UNAVAILABLE
            if status in (403, 429):
                message = error if isinstance(error, str) else details.get("message")
                if code in ("insufficient_quota", "billing_hard_limit_reached") or (
                    isinstance(message, str) and any(
                        term in message.lower()
                        for term in ("credits", "billing", "spending limit")
                    )
                ):
                    return ProviderFailure.BILLING_RESTRICTED
        except (ValueError, AttributeError):
            pass
    return _STATUS_FAILURES.get(status, ProviderFailure.REQUEST_FAILED)


async def complete_chat(base_url: str, api_key: str, model: str, message: str) -> str:
    """Return text or raise a diagnostic that contains no upstream data."""
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{base_url}/chat/completions",
                json={"model": model, "messages": [{"role": "user", "content": message}]},
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            )
            response.raise_for_status()
    except httpx.TimeoutException:
        raise LLMProviderDiagnosticError(ProviderFailure.TIMEOUT) from None
    except httpx.HTTPStatusError as exc:
        raise LLMProviderDiagnosticError(_classify(exc.response)) from None
    except (httpx.NetworkError, httpx.ProxyError):
        raise LLMProviderDiagnosticError(ProviderFailure.NETWORK_UNAVAILABLE) from None
    except (httpx.HTTPError, httpx.InvalidURL):
        raise LLMProviderDiagnosticError(ProviderFailure.REQUEST_FAILED) from None

    try:
        content = response.json()["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        raise LLMProviderDiagnosticError(ProviderFailure.REQUEST_FAILED) from None
    if not isinstance(content, str) or not content.strip():
        raise LLMProviderDiagnosticError(ProviderFailure.REQUEST_FAILED)
    return content.strip()
