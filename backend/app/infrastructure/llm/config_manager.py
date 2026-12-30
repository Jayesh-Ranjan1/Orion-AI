"""Purpose: manage runtime LLM provider configuration safely and centrally."""

from __future__ import annotations

import base64
import ctypes
import json
import logging
import sys
from collections.abc import Awaitable, Callable
from ctypes import wintypes
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any

from app.core.config import Settings
from app.core.errors import LLMConfigurationError, LLMProviderDiagnosticError, LLMProviderError, ProviderFailure
from app.infrastructure.llm.factory import (
    create_llm_provider_from_config,
    mask_api_key,
    normalize_provider_name,
    provider_display_name,
)
from app.infrastructure.llm.provider import (
    BaseLLMProvider,
    LLMProviderConfig,
    ProviderConnectionState,
    ProviderStatus,
)

from app.infrastructure.llm.providers.ollama_provider import DEFAULT_OLLAMA_URL, OllamaProvider
from app.infrastructure.llm.providers.huggingface_provider import SPACE_MODEL

logger = logging.getLogger(__name__)

DEFAULT_MODELS = {
    "huggingface": SPACE_MODEL,
    "ollama": "",
    "gemini": "gemini-2.0-flash",
    "groq": "llama-3.1-8b-instant",
    "grok": "grok-3-mini",
}

DEFAULT_BASE_URLS = {
    "huggingface": None,
    "ollama": DEFAULT_OLLAMA_URL,
    "gemini": None,
    "groq": "https://api.groq.com/openai/v1",
    "grok": "https://api.x.ai/v1",
}

SUPPORTED_PROVIDERS = ("gemini", "groq", "grok", "ollama", "huggingface")
SUPPORTED_EXECUTION_MODES = ("AUTOMATIC", "MANUAL", "LOCAL_ONLY")
DEFAULT_EXECUTION_MODE = "MANUAL"

ConnectionProbe = Callable[[BaseLLMProvider], Awaitable[str]]


@dataclass(frozen=True)
class ManagedProviderConfig:
    """Provider configuration held by the runtime manager."""

    provider: str
    api_key: str | None
    model: str
    base_url: str | None = None
    status: ProviderConnectionState = ProviderConnectionState.NOT_CONFIGURED
    last_tested_at: str | None = None
    latency_ms: int | None = None
    message: str | None = None

    @property
    def configured(self) -> bool:
        """Return whether this provider has an API key."""
        return bool(self.model) if self.provider == "ollama" else bool(self.api_key)

    @property
    def connected(self) -> bool:
        """Return whether this provider most recently tested online."""
        return self.status is ProviderConnectionState.ONLINE

    def to_llm_config(self) -> LLMProviderConfig:
        """Return provider configuration for concrete provider creation."""
        return LLMProviderConfig(
            provider=self.provider,
            api_key=self.api_key,
            model=self.model,
            base_url=self.base_url,
        )

    def to_status(self) -> ProviderStatus:
        """Return safe public status without exposing secrets."""
        return ProviderStatus(
            provider=provider_display_name(self.provider),
            configured=self.configured,
            connected=self.connected,
            model=self.model,
            status=self.status.value,
            base_url=self.base_url,
            api_key_masked=None if self.provider == "huggingface" else mask_api_key(self.api_key),
            last_tested_at=self.last_tested_at,
            latency_ms=self.latency_ms,
            message=self.message,
        )


@dataclass(frozen=True)
class ProviderOperationResult:
    """Safe result returned by provider test and switch operations."""

    success: bool
    status: ProviderStatus
    active_provider: str
    message: str


class SecretProtector:
    """Protect local API keys before writing runtime configuration to disk."""

    def protect(self, value: str) -> dict[str, str]:
        """Return a JSON-safe protected secret payload."""
        if sys.platform == "win32":
            return {"method": "windows-dpapi", "value": self._protect_windows(value)}
        encoded = base64.b64encode(value.encode("utf-8")).decode("ascii")
        return {"method": "base64-local", "value": encoded}

    def reveal(self, payload: dict[str, str] | None) -> str | None:
        """Reveal a previously protected secret payload."""
        if not payload:
            return None

        method = payload.get("method")
        value = payload.get("value")
        if not value:
            return None

        if method == "windows-dpapi" and sys.platform == "win32":
            return self._reveal_windows(value)
        if method == "base64-local":
            return base64.b64decode(value.encode("ascii")).decode("utf-8")
        return None

    def _protect_windows(self, value: str) -> str:
        """Protect a secret with Windows Data Protection API."""
        encrypted = self._crypt_protect(value.encode("utf-8"))
        return base64.b64encode(encrypted).decode("ascii")

    def _reveal_windows(self, value: str) -> str:
        """Reveal a Windows Data Protection API protected secret."""
        encrypted = base64.b64decode(value.encode("ascii"))
        return self._crypt_unprotect(encrypted).decode("utf-8")

    def _crypt_protect(self, data: bytes) -> bytes:
        """Call CryptProtectData."""
        blob_in = _DataBlob.from_bytes(data)
        blob_out = _DataBlob()
        if not ctypes.windll.crypt32.CryptProtectData(
            ctypes.byref(blob_in),
            None,
            None,
            None,
            None,
            0,
            ctypes.byref(blob_out),
        ):
            raise LLMConfigurationError("Unable to protect provider API key.")
        try:
            return ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(blob_out.pbData)

    def _crypt_unprotect(self, data: bytes) -> bytes:
        """Call CryptUnprotectData."""
        blob_in = _DataBlob.from_bytes(data)
        blob_out = _DataBlob()
        if not ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(blob_in),
            None,
            None,
            None,
            None,
            0,
            ctypes.byref(blob_out),
        ):
            raise LLMConfigurationError("Unable to read protected provider API key.")
        try:
            return ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(blob_out.pbData)


class _DataBlob(ctypes.Structure):
    """Windows DATA_BLOB structure for DPAPI calls."""

    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    @classmethod
    def from_bytes(cls, data: bytes) -> _DataBlob:
        """Create a DATA_BLOB backed by a Python bytes buffer."""
        buffer = ctypes.create_string_buffer(data)
        blob = cls(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
        blob._buffer = buffer  # type: ignore[attr-defined]
        return blob


class ProviderConfigManager:
    """Single source of truth for Orion's active runtime LLM provider."""

    def __init__(
        self,
        settings: Settings,
        config_path: Path | None = None,
        connection_probe: ConnectionProbe | None = None,
    ) -> None:
        """Load runtime provider configuration from defaults, environment, then persistence."""
        self._settings = settings
        self._config_path = config_path or self._default_config_path(settings)
        self._connection_probe = connection_probe or self._default_connection_probe
        self._protector = SecretProtector()
        self._providers = self._providers_from_settings(settings)
        self._execution_mode = self._normalize_execution_mode(settings.provider_execution_mode)
        active_provider = normalize_provider_name(settings.llm_provider)
        self._active_provider = active_provider if active_provider in SUPPORTED_PROVIDERS else "groq"
        self._load_persistent_config()

    def get_active_provider(self) -> str:
        """Return the normalized active provider key."""
        return self._active_provider

    @property
    def local_policy_path(self) -> Path:
        """Store non-secret routing preferences independently of active provider settings."""
        return self._config_path.with_name("local_model_policy.json")

    def get_execution_mode(self) -> str:
        """Return the active provider execution mode."""
        return self._execution_mode

    def set_execution_mode(self, mode: str) -> str:
        """Persist the active execution mode."""
        self._execution_mode = self._normalize_execution_mode(mode)
        self._save_persistent_config()
        return self._execution_mode

    def get_provider_config(self, provider: str | None = None) -> ManagedProviderConfig:
        """Return runtime configuration for one provider."""
        normalized = normalize_provider_name(provider or self._active_provider)
        self._ensure_supported(normalized)
        return self._providers[normalized]

    def get_active_config(self) -> ManagedProviderConfig:
        """Return configuration for the currently active provider."""
        return self.get_provider_config(self._active_provider)

    def create_active_provider(self) -> BaseLLMProvider:
        """Create the currently active concrete provider."""
        return create_llm_provider_from_config(self.get_active_config().to_llm_config())

    def create_provider(self, provider: str | None = None) -> BaseLLMProvider:
        """Create a concrete provider by id or the active provider when omitted."""
        return create_llm_provider_from_config(self.get_provider_config(provider).to_llm_config())

    def get_status(self, provider: str | None = None) -> ProviderStatus:
        """Return safe provider status."""
        return replace(self.get_provider_config(provider).to_status(), execution_mode=self.get_execution_mode())

    def list_statuses(self) -> list[ProviderStatus]:
        """Return safe statuses for all supported providers."""
        execution_mode = self.get_execution_mode()
        return [replace(self._providers[name].to_status(), execution_mode=execution_mode) for name in SUPPORTED_PROVIDERS]

    def update_api_key(self, provider: str, api_key: str) -> ManagedProviderConfig:
        """Update a provider API key in memory without activating it."""
        normalized = normalize_provider_name(provider)
        if normalized == "huggingface":
            raise LLMConfigurationError("Hugging Face credentials are server-configured only.")
        current = self.get_provider_config(normalized)
        updated = replace(
            current,
            api_key=api_key.strip() or None,
            status=self._status_for_key(api_key),
            message=self._message_for_key(api_key),
        )
        self._providers[normalized] = updated
        return updated

    def update_model(self, provider: str, model: str) -> ManagedProviderConfig:
        """Update a provider model in memory without activating it."""
        normalized = normalize_provider_name(provider)
        if normalized == "huggingface" and model.strip() != SPACE_MODEL:
            raise LLMConfigurationError("The Space has a fixed model.")
        current = self.get_provider_config(normalized)
        model_value = model.strip() or DEFAULT_MODELS[normalized]
        updated = replace(current, model=model_value)
        self._providers[normalized] = updated
        return updated

    def update_base_url(self, provider: str, base_url: str | None) -> ManagedProviderConfig:
        """Update a provider base URL in memory without activating it."""
        normalized = normalize_provider_name(provider)
        current = self.get_provider_config(normalized)
        value = base_url.strip().rstrip("/") if base_url else DEFAULT_BASE_URLS[normalized]
        updated = replace(current, base_url=value)
        self._providers[normalized] = updated
        return updated

    def validate_configuration(self, config: ManagedProviderConfig) -> None:
        """Validate provider configuration before testing or activating."""
        self._ensure_supported(config.provider)
        if config.provider == "ollama":
            return  # The adapter checks installed models, including an empty selection.
        if not config.api_key:
            raise LLMConfigurationError("Provider API key is required.")
        if len(config.api_key.strip()) < 8:
            raise LLMConfigurationError("Provider API key appears to be too short.")
        if not config.model.strip():
            raise LLMConfigurationError("Provider model is required.")

    async def test_connection(
        self,
        provider: str,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
    ) -> ProviderOperationResult:
        """Test a candidate provider configuration without activating it."""
        started_at = perf_counter()
        candidate = self._safe_candidate_config(provider, api_key, model, base_url)

        try:
            self.validate_configuration(candidate)
            llm_provider = create_llm_provider_from_config(candidate.to_llm_config())
            await self._connection_probe(llm_provider)
            status = ProviderConnectionState.ONLINE
            message = "Provider connection test succeeded."
            success = True
        except LLMConfigurationError as exc:
            missing_key = candidate.provider in SUPPORTED_PROVIDERS and not candidate.configured
            status = ProviderConnectionState.NOT_CONFIGURED if missing_key else ProviderConnectionState.AUTH_ERROR
            message = self._message_for_key(None) if missing_key else self._sanitize_error(exc)
            if candidate.provider == "ollama":
                status = ProviderConnectionState.ERROR
                message = "Ollama requires a loopback HTTP endpoint."
            success = False
        except LLMProviderError as exc:
            invalid_credentials = (
                isinstance(exc, LLMProviderDiagnosticError) and exc.failure is ProviderFailure.INVALID_CREDENTIALS
            )
            status = ProviderConnectionState.AUTH_ERROR if invalid_credentials else ProviderConnectionState.OFFLINE
            message = self._sanitize_error(exc)
            success = False
        except Exception:
            logger.error("Unexpected provider connection test failure.")
            status = ProviderConnectionState.ERROR
            message = "Provider configured but unreachable."
            success = False

        tested = replace(
            candidate,
            status=status,
            last_tested_at=self._now(),
            latency_ms=round((perf_counter() - started_at) * 1000),
            message=message,
        )
        return ProviderOperationResult(
            success=success,
            status=replace(tested.to_status(), execution_mode=self.get_execution_mode()),
            active_provider=provider_display_name(self._active_provider),
            message=message,
        )

    async def activate_provider(
        self,
        provider: str,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        execution_mode: str | None = None,
    ) -> ProviderOperationResult:
        """Test and activate a provider only when validation succeeds."""
        previous_provider = self._active_provider
        if normalize_provider_name(provider) == "huggingface" and self._normalize_execution_mode(
            execution_mode or self.get_execution_mode()
        ) != "MANUAL":
            raise LLMConfigurationError("Hugging Face activation requires MANUAL mode.")
        result = await self.test_connection(provider, api_key, model, base_url)
        candidate_provider = normalize_provider_name(provider)

        if not result.success:
            logger.info(
                "Provider switch rejected provider=%s active_provider=%s status=%s",
                candidate_provider,
                previous_provider,
                result.status.status,
            )
            return ProviderOperationResult(
                success=False,
                status=result.status,
                active_provider=provider_display_name(previous_provider),
                message=(
                    f"Unable to activate {provider_display_name(candidate_provider)}. "
                    f"The current provider remains {provider_display_name(previous_provider)}. "
                    f"{result.message}"
                ),
            )

        updated = self._candidate_config(provider, api_key, model, base_url)
        updated = replace(
            updated,
            status=ProviderConnectionState.ONLINE,
            last_tested_at=result.status.last_tested_at,
            latency_ms=result.status.latency_ms,
            message="Provider is online and active.",
        )
        self._providers[candidate_provider] = updated
        self._active_provider = candidate_provider
        if execution_mode is not None:
            self._execution_mode = self._normalize_execution_mode(execution_mode)
        self._save_persistent_config()
        logger.info("Provider activated provider=%s model=%s", candidate_provider, updated.model)
        return ProviderOperationResult(
            success=True,
            status=self.get_status(),
            active_provider=provider_display_name(candidate_provider),
            message="Provider activated successfully.",
        )

    def mark_provider_online(self, provider: str | None, latency_ms: int | None = None) -> ManagedProviderConfig:
        """Mark a provider online after a real successful provider call."""
        normalized = normalize_provider_name(provider or self._active_provider)
        current = self.get_provider_config(normalized)
        updated = replace(
            current,
            status=ProviderConnectionState.ONLINE,
            last_tested_at=self._now(),
            latency_ms=latency_ms,
            message="Provider is online.",
        )
        self._providers[normalized] = updated
        self._save_persistent_config()
        return updated

    def mark_provider_failure(self, provider: str | None, error: Exception) -> ManagedProviderConfig:
        """Mark a provider failed after a real provider call failure."""
        normalized = normalize_provider_name(provider or self._active_provider)
        current = self.get_provider_config(normalized)
        status = ProviderConnectionState.AUTH_ERROR if isinstance(error, LLMConfigurationError) else ProviderConnectionState.OFFLINE
        updated = replace(current, status=status, last_tested_at=self._now(), message=self._sanitize_error(error))
        self._providers[normalized] = updated
        self._save_persistent_config()
        return updated

    def deactivate_provider(self, provider: str) -> ManagedProviderConfig:
        """Mark a provider offline without removing its saved configuration."""
        normalized = normalize_provider_name(provider)
        current = self.get_provider_config(normalized)
        updated = replace(current, status=ProviderConnectionState.OFFLINE, message="Provider was deactivated.")
        self._providers[normalized] = updated
        if normalized == self._active_provider:
            self._save_persistent_config()
        return updated

    def _candidate_config(
        self,
        provider: str,
        api_key: str | None,
        model: str | None,
        base_url: str | None,
    ) -> ManagedProviderConfig:
        """Merge form values over existing provider configuration."""
        normalized = normalize_provider_name(provider)
        current = self.get_provider_config(normalized)
        if normalized == "huggingface":
            if api_key is not None or base_url is not None or (model and model != SPACE_MODEL):
                raise LLMConfigurationError("Hugging Face Space settings are server-configured only.")
            return current
        key = api_key.strip() if api_key is not None else current.api_key
        if normalized == "ollama":
            key = None
        model_value = model.strip() if model is not None and model.strip() else current.model
        base_value = base_url.strip().rstrip("/") or DEFAULT_BASE_URLS[normalized] if base_url is not None else current.base_url
        return replace(current, api_key=key, model=model_value, base_url=base_value)

    def _safe_candidate_config(
        self,
        provider: str,
        api_key: str | None,
        model: str | None,
        base_url: str | None,
    ) -> ManagedProviderConfig:
        """Return a candidate config even for unsupported provider names."""
        normalized = normalize_provider_name(provider)
        if normalized in SUPPORTED_PROVIDERS:
            return self._candidate_config(provider, api_key, model, base_url)
        return ManagedProviderConfig(
            provider=provider.strip() or "Unknown",
            api_key=api_key.strip() if api_key is not None else None,
            model=model.strip() if model else "Unknown",
            base_url=base_url.strip().rstrip("/") if base_url else None,
            status=ProviderConnectionState.ERROR,
            message="Unsupported provider.",
        )

    def _providers_from_settings(self, settings: Settings) -> dict[str, ManagedProviderConfig]:
        """Build provider configurations from environment settings."""
        providers = {
            name: ManagedProviderConfig(
                provider=name,
                api_key=None,
                model=DEFAULT_MODELS[name],
                base_url=DEFAULT_BASE_URLS[name],
                status=ProviderConnectionState.NOT_CONFIGURED,
                message="Provider API key is not configured.",
            )
            for name in SUPPORTED_PROVIDERS
        }

        providers["ollama"] = replace(
            providers["ollama"],
            model=settings.ollama_model.strip(),
            status=ProviderConnectionState.OFFLINE if settings.ollama_model.strip() else ProviderConnectionState.NOT_CONFIGURED,
            message="Connection has not been tested." if settings.ollama_model.strip() else "Select an installed Ollama model.",
        )
        providers["gemini"] = self._merge_provider_from_settings(
            providers["gemini"],
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            base_url=None,
        )
        providers["huggingface"] = self._merge_provider_from_settings(
            providers["huggingface"], settings.hf_token.get_secret_value() if settings.hf_token else None,
            SPACE_MODEL, None,
        )
        providers["groq"] = self._merge_provider_from_settings(
            providers["groq"],
            api_key=settings.groq_api_key,
            model=settings.groq_model,
            base_url=settings.groq_base_url,
        )
        providers["grok"] = self._merge_provider_from_settings(
            providers["grok"],
            api_key=settings.active_xai_api_key,
            model=settings.grok_model,
            base_url=settings.grok_base_url,
        )
        return providers

    def _merge_provider_from_settings(
        self,
        current: ManagedProviderConfig,
        api_key: str | None,
        model: str,
        base_url: str | None,
    ) -> ManagedProviderConfig:
        """Merge environment values into one provider configuration."""
        return replace(
            current,
            api_key=api_key,
            model=model,
            base_url=base_url,
            status=self._status_for_key(api_key),
            message=self._message_for_key(api_key),
        )

    def _load_persistent_config(self) -> None:
        """Load persisted provider configuration when available."""
        if not self._config_path.exists():
            return

        try:
            data = json.loads(self._config_path.read_text(encoding="utf-8"))
            active = normalize_provider_name(str(data.get("selected_provider", self._active_provider)))
            self._execution_mode = self._normalize_execution_mode(data.get("execution_mode", self._execution_mode))
            provider_data = data.get("providers", {})
            if isinstance(provider_data, dict):
                self._load_provider_payloads(provider_data)
            if active in SUPPORTED_PROVIDERS:
                self._active_provider = active
        except Exception:
            logger.exception(
                "Runtime provider configuration could not be loaded. "
                "Falling back to environment configuration."
            )

    def _load_provider_payloads(self, provider_data: dict[str, Any]) -> None:
        """Load persisted provider payloads into the in-memory registry."""
        for provider, payload in provider_data.items():
            normalized = normalize_provider_name(provider)
            if normalized not in SUPPORTED_PROVIDERS or not isinstance(payload, dict):
                continue
            if normalized == "huggingface":
                continue

            current = self._providers[normalized]
            secret_payload = payload.get("api_key_protected")
            api_key = None if normalized == "ollama" else self._protector.reveal(
                secret_payload if isinstance(secret_payload, dict) else None
            )
            model = str(payload.get("model") or current.model)
            self._providers[normalized] = replace(
                current,
                api_key=api_key or current.api_key,
                model=model,
                base_url=str(payload.get("base_url")) if payload.get("base_url") else current.base_url,
                status=self._parse_status(payload.get("status"), bool(model if normalized == "ollama" else api_key or current.api_key)),
                last_tested_at=str(payload.get("last_tested_at")) if payload.get("last_tested_at") else None,
                latency_ms=int(payload["latency_ms"]) if payload.get("latency_ms") is not None else None,
                message=str(payload.get("message")) if payload.get("message") else current.message,
            )

    def _save_persistent_config(self) -> None:
        """Persist runtime provider configuration without storing plaintext keys."""
        self._config_path.parent.mkdir(parents=True, exist_ok=True)
        data: dict[str, Any] = {
            "selected_provider": self._active_provider,
            "execution_mode": self._execution_mode,
            "providers": {},
        }
        for provider, config in self._providers.items():
            payload = asdict(config)
            payload.pop("api_key", None)
            payload["status"] = config.status.value
            key = config.api_key if provider != "huggingface" else None
            payload["api_key_masked"] = mask_api_key(key)
            payload["api_key_protected"] = self._protector.protect(key) if key else None
            data["providers"][provider] = payload
        self._config_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    async def discover_ollama_models(self) -> list[str]:
        """Query the configured loopback server without changing runtime state."""
        config = self.get_provider_config("ollama")
        return await OllamaProvider(config.model, config.base_url or DEFAULT_OLLAMA_URL).discover_models()

    async def _default_connection_probe(self, provider: BaseLLMProvider) -> str:
        """Run a minimal real provider request for connectivity testing."""
        return await provider.generate_response("Reply with only OK to confirm the Orion provider connection.")

    def _ensure_supported(self, provider: str) -> None:
        """Raise when a provider is not supported."""
        if normalize_provider_name(provider) not in SUPPORTED_PROVIDERS:
            raise LLMConfigurationError(f"Unsupported LLM provider: {provider}")

    def _normalize_execution_mode(self, mode: object) -> str:
        """Normalize execution mode values from env, persistence, and API requests."""
        normalized = str(mode or DEFAULT_EXECUTION_MODE).strip().upper().replace("-", "_")
        return normalized if normalized in SUPPORTED_EXECUTION_MODES else DEFAULT_EXECUTION_MODE

    def _status_for_key(self, api_key: str | None) -> ProviderConnectionState:
        """Return initial untested status based on key presence."""
        return ProviderConnectionState.OFFLINE if api_key else ProviderConnectionState.NOT_CONFIGURED

    def _message_for_key(self, api_key: str | None) -> str:
        """Return initial status message based on key presence."""
        return "Connection has not been tested." if api_key else "Provider API key is not configured."

    def _parse_status(self, value: object, configured: bool) -> ProviderConnectionState:
        """Parse persisted provider status safely."""
        if not configured:
            return ProviderConnectionState.NOT_CONFIGURED
        try:
            return ProviderConnectionState(str(value))
        except ValueError:
            return ProviderConnectionState.OFFLINE

    def _sanitize_error(self, exc: Exception) -> str:
        """Return a user-safe provider error message."""
        if isinstance(exc, LLMProviderDiagnosticError):
            return exc.failure.value
        if isinstance(exc, LLMConfigurationError):
            return "Authentication failed. Check the API key and provider settings."
        return "Provider configured but unreachable."

    def _now(self) -> str:
        """Return the current UTC timestamp."""
        return datetime.now(UTC).isoformat()

    def _default_config_path(self, settings: Settings) -> Path:
        """Return configured runtime provider path or Orion's local config path."""
        if settings.runtime_provider_config_path:
            return Path(settings.runtime_provider_config_path)
        return Path(__file__).resolve().parents[3] / "config" / "runtime_provider.json"





