"""Purpose: define HTTP request and response schemas for the backend API."""

from typing import Any

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Response schema for service health checks."""

    status: str = Field(description="Current service status.")


class ProviderStatusResponse(BaseModel):
    """Response schema for active LLM provider status."""

    current_provider: str = Field(description="Configured provider name.")
    configured: bool = Field(description="Whether the required provider key is configured.")
    connected: bool = Field(description="Whether Orion can use the configured provider.")
    model: str = Field(description="Configured model for the active provider.")
    status: str = Field(default="NOT_CONFIGURED", description="Runtime provider state.")
    execution_mode: str = Field(default="MANUAL", description="Runtime provider execution mode.")
    base_url: str | None = Field(default=None, description="Configured provider base URL when applicable.")
    api_key_masked: str | None = Field(default=None, description="Masked API key marker when configured.")
    last_tested_at: str | None = Field(default=None, description="UTC timestamp of the last connection test.")
    latency_ms: int | None = Field(default=None, description="Last provider connection test latency in milliseconds.")
    message: str | None = Field(default=None, description="Safe provider status message.")


class ProviderConfigItem(BaseModel):
    """Safe provider configuration item for Developer Mode."""

    provider: str = Field(description="Provider display name.")
    configured: bool = Field(description="Whether an API key is configured.")
    connected: bool = Field(description="Whether the most recent connection test succeeded.")
    model: str = Field(description="Configured model.")
    status: str = Field(description="Runtime provider state.")
    execution_mode: str = Field(default="MANUAL", description="Runtime provider execution mode.")
    base_url: str | None = Field(default=None, description="Configured provider base URL when applicable.")
    api_key_masked: str | None = Field(default=None, description="Masked API key marker when configured.")
    last_tested_at: str | None = Field(default=None, description="UTC timestamp of the last connection test.")
    latency_ms: int | None = Field(default=None, description="Last provider connection test latency in milliseconds.")
    message: str | None = Field(default=None, description="Safe provider status message.")


class ProviderConfigResponse(BaseModel):
    """Safe runtime provider configuration response."""

    active_provider: str = Field(description="Active provider display name.")
    execution_mode: str = Field(default="MANUAL", description="Runtime provider execution mode.")
    providers: list[ProviderConfigItem] = Field(description="Safe provider configuration summaries.")


class ProviderSwitchRequest(BaseModel):
    """Request schema for provider test and switch operations."""

    provider: str = Field(min_length=1, description="Provider to configure or activate.")
    api_key: str | None = Field(default=None, description="New API key supplied by the user. Never returned by the API.")
    model: str | None = Field(default=None, description="Provider model override.")
    base_url: str | None = Field(default=None, description="Provider base URL override where applicable.")
    execution_mode: str | None = Field(default=None, description="Execution mode to persist with a successful switch.")


class ProviderOperationResponse(BaseModel):
    """Safe response for provider test and switch operations."""

    success: bool = Field(description="Whether the provider operation succeeded.")
    provider: str = Field(description="Provider display name for the tested or activated configuration.")
    active_provider: str = Field(description="Provider that remains active after the operation.")
    configured: bool = Field(description="Whether an API key is configured.")
    online: bool = Field(description="Whether the provider is online.")
    connected: bool = Field(description="Backward-compatible online flag.")
    model: str = Field(description="Configured model.")
    status: str = Field(description="Runtime provider state.")
    execution_mode: str = Field(default="MANUAL", description="Runtime provider execution mode after the operation.")
    base_url: str | None = Field(default=None, description="Configured provider base URL when applicable.")
    api_key_masked: str | None = Field(default=None, description="Masked API key marker when configured.")
    last_tested_at: str | None = Field(default=None, description="UTC timestamp of the last connection test.")
    latency_ms: int | None = Field(default=None, description="Provider connection test latency in milliseconds.")
    message: str = Field(description="Safe provider operation message.")


class RouterStatusResponse(BaseModel):
    """Safe Smart Model Router status response."""

    execution_mode: str = Field(description="Active provider execution mode.")
    active_provider: str = Field(description="Active manual provider display name.")
    providers: list[ProviderConfigItem] = Field(description="Safe provider capability/status summaries.")
    supported_task_types: list[str] = Field(description="Task categories understood by the router.")
    supported_capabilities: list[str] = Field(description="Capabilities used for provider scoring.")


class CacheStatsResponse(BaseModel):
    """Response schema for cache analytics."""

    hits: int = Field(description="Number of cache hits.")
    misses: int = Field(description="Number of cache misses.")
    entries: int = Field(description="Number of active cache entries.")
    ttl_seconds: int = Field(description="Cache TTL in seconds.")
    estimated_api_calls_saved: int = Field(description="Estimated provider calls avoided by cache hits.")
    llm_calls: int = Field(description="Number of successful LLM calls recorded by the cache layer.")
    average_cache_response_time_ms: int = Field(description="Average cache hit response time in milliseconds.")
    average_llm_response_time_ms: int = Field(description="Average successful provider response time in milliseconds.")


class CacheEntryResponse(BaseModel):
    """Response schema for one development cache entry."""

    key: str = Field(description="Normalized cache key.")
    value: str = Field(description="Cached LLM response.")
    created_at: str = Field(description="UTC creation timestamp.")
    expires_at: str = Field(description="UTC expiration timestamp.")
    ttl_remaining_seconds: int = Field(description="Remaining TTL in seconds.")


class CacheDeleteResponse(BaseModel):
    """Response schema for cache delete operations."""

    deleted: bool = Field(description="Whether a cache entry was deleted.")


class ChatRequest(BaseModel):
    """Request schema for a single chat message."""

    model_config = {"extra": "forbid"}
    message: str = Field(min_length=1, max_length=16000, description="User message sent to Orion AI.")
    conversation_id: str = Field(default="default", pattern=r"^(default|[a-f0-9]{32})$")


class OrionInsight(BaseModel):
    """Response metadata explaining how Orion handled a request."""

    intent: str = Field(description="Detected user intent.")
    local_executions: list[dict[str, Any]] | None = None
    execution_method: str | None = None
    routing_latency_ms: float | None = None
    web_sources: list[dict[str, str]] | None = None
    actual_tokens: dict[str, int] | None = None
    context_optimization: list[dict[str, Any]] | None = None
    retrieval_latency_ms: float | None = None
    retrieved_at: str | None = None
    inference_latency_ms: int | None = None
    memory_status: str | None = None
    memory_items: list[dict[str, Any]] | None = None
    memory_recent_turns: list[int] | None = None
    memory_hits: int | None = None
    memory_retrieval_ms: float | None = None
    memory_stored_points: int | None = None
    memory_context_bytes: int | None = None
    response_cache_hits: int | None = None
    response_cache_misses: int | None = None
    handler: str = Field(description="Handler selected by the Decision Engine.")
    provider: str = Field(description="Provider used for the response.")
    used_llm: bool = Field(description="Whether the request called an LLM.")
    response_time_ms: int = Field(description="Total Decision Engine response time in milliseconds.")
    reason: str = Field(description="Short explanation for the selected route.")
    cache_status: str = Field(default="Bypassed", description="Cache status for the request.")
    response_source: str = Field(default="Local", description="Source that produced the response.")
    cache_lookup_time_ms: int = Field(default=0, description="Cache lookup time in milliseconds.")
    provider_time_ms: int = Field(default=0, description="Provider response time in milliseconds.")
    cre_used: bool = Field(default=False, description="Whether the CRE produced the response.")
    reasoning_module: str | None = Field(default=None, description="CRE module used for local reasoning.")
    operation: str | None = Field(default=None, description="CRE operation used for local reasoning.")
    reasoning_type: str | None = Field(default=None, description="Type of local reasoning performed by CRE.")
    local_library_used: str | None = Field(default=None, description="Local deterministic library used by CRE.")
    reasoning_mode: str | None = Field(default=None, description="Overall HRE reasoning mode.")
    total_tasks: int = Field(default=1, description="Total HRE tasks executed.")
    local_tasks: int = Field(default=0, description="Number of locally executed HRE tasks.")
    llm_tasks: int = Field(default=0, description="Number of provider-executed HRE tasks.")
    execution_order: list[str] | None = Field(default=None, description="Ordered HRE task operations.")
    fallback_used: bool = Field(default=False, description="Whether HRE used provider fallback after local failure.")
    tokens_saved: bool = Field(default=False, description="Whether HRE minimized provider prompt scope.")
    execution_id: str | None = Field(default=None, description="Unique HRE/EOE execution trace ID.")
    execution_timeline: list[dict[str, Any]] | None = Field(default=None, description="Chronological EOE execution timeline.")
    reasoning_explanation: str | None = Field(default=None, description="Human-readable explanation of Orion execution strategy.")
    performance_metrics: dict[str, Any] | None = Field(default=None, description="Aggregated EOE performance metrics.")
    confidence: int | None = Field(default=None, description="Deterministic confidence score from execution metadata.")
    execution_trace: dict[str, Any] | None = Field(default=None, description="Developer-facing EOE trace summary.")
    token_analytics: dict[str, Any] | None = Field(default=None, description="Estimated prompt optimization analytics.")
    execution_mode: str | None = Field(default=None, description="Provider execution mode used by the router.")
    task_type: str | None = Field(default=None, description="Smart Router task type.")
    required_capabilities: list[str] | None = Field(default=None, description="Capabilities identified by the Smart Router.")
    selected_model: str | None = Field(default=None, description="Model selected by the Smart Router.")
    routing_reason: str | None = Field(default=None, description="Safe Smart Router decision reason.")
    routing_score: int | None = Field(default=None, description="Smart Router score for the selected path.")


class ChatResponse(BaseModel):
    """Response schema for a chat request."""

    response: str = Field(description="Text returned by Orion AI.")
    orion_insight: OrionInsight = Field(description="Routing metadata for the response.")


class ErrorResponse(BaseModel):
    """Response schema for expected API errors."""

    detail: str = Field(description="Human-readable error detail.")
