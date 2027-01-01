export type ExecutionTimelineEvent = {
  step_number: number;
  component: string;
  description: string;
  execution_type: "LOCAL" | "LLM" | "SYSTEM" | string;
  status: "COMPLETED" | "FAILED" | "RECOVERED" | string;
  start_time: string;
  end_time: string;
  duration_ms: number;
};

export type PerformanceMetrics = {
  total_execution_time_ms: number;
  local_computation_time_ms: number;
  llm_execution_time_ms: number;
  local_tasks: number;
  llm_tasks: number;
  fallback_events: number;
  reasoning_modules_executed: number;
  estimated_tokens_saved: number;
};

export type ExecutionTrace = {
  execution_id: string;
  components_executed: string[];
  cre_modules_used: string[];
  provider_selected: string;
  execution_duration_ms: number;
  errors: string[];
  fallbacks: string[];
};

export type TokenAnalytics = {
  original_prompt_size: number;
  optimized_prompt_size: number;
  estimated_tokens_saved: number;
  estimated_cost_saved: number | null;
};

export type OrionInsight = {
  execution_mode?: string | null;
  task_type?: string | null;
  selected_model?: string | null;
  routing_reason?: string | null;
  local_executions?: Array<{ model: string | null; category: string; status: string; reason: string; latency_ms: number; usage: { prompt_eval_count?: number; eval_count?: number } }> | null;
  execution_method?: string | null;
  routing_latency_ms?: number | null;
  retrieval_latency_ms?: number | null;
  retrieved_at?: string | null;
  inference_latency_ms?: number | null;
  memory_status?: "HIT" | "MISS" | null;
  memory_items?: Array<{ id: number; kind: string; turn_id: number; conflict: boolean; updated_at: number }>;
  memory_recent_turns?: number[];
  memory_hits?: number | null;
  memory_retrieval_ms?: number | null;
  memory_stored_points?: number | null;
  memory_context_bytes?: number | null;
  response_cache_hits?: number | null;
  response_cache_misses?: number | null;
  web_sources?: Array<{ title: string; url: string }> | null;
  actual_tokens?: { prompt_eval_count?: number; eval_count?: number } | null;
  context_optimization?: Array<{
    classification: string; method: string; original_context_bytes: number; optimized_context_bytes: number;
    original_input_estimated_tokens: number; optimized_input_estimated_tokens: number;
    optimization_latency_ms: number; reserved_output_tokens: number; measured_input_tokens_saved: number | null;
  }> | null;
  intent: string;
  handler: string;
  provider: string;
  used_llm: boolean;
  response_time_ms: number;
  reason: string;
  cache_status: string;
  response_source: string;
  cache_lookup_time_ms: number;
  provider_time_ms: number;
  cre_used?: boolean;
  reasoning_module?: string | null;
  operation?: string | null;
  reasoning_type?: string | null;
  local_library_used?: string | null;
  reasoning_mode?: string | null;
  total_tasks?: number;
  local_tasks?: number;
  llm_tasks?: number;
  execution_order?: string[] | null;
  fallback_used?: boolean;
  tokens_saved?: boolean;
  execution_id?: string | null;
  execution_timeline?: ExecutionTimelineEvent[] | null;
  reasoning_explanation?: string | null;
  performance_metrics?: PerformanceMetrics | null;
  confidence?: number | null;
  execution_trace?: ExecutionTrace | null;
  token_analytics?: TokenAnalytics | null;
};

export type ChatResponse = {
  response: string;
  orion_insight: OrionInsight;
};

export type ProviderRuntimeStatus = "NOT_CONFIGURED" | "CONNECTING" | "ONLINE" | "OFFLINE" | "AUTH_ERROR" | "ERROR" | string;

export type ProviderStatusResponse = {
  current_provider: string;
  configured: boolean;
  connected: boolean;
  model: string;
  status?: ProviderRuntimeStatus;
  base_url?: string | null;
  api_key_masked?: string | null;
  last_tested_at?: string | null;
  latency_ms?: number | null;
  message?: string | null;
};

export type ProviderConfigItem = {
  provider: string;
  configured: boolean;
  connected: boolean;
  model: string;
  status: ProviderRuntimeStatus;
  base_url?: string | null;
  api_key_masked?: string | null;
  last_tested_at?: string | null;
  latency_ms?: number | null;
  message?: string | null;
};

export type ProviderConfigResponse = {
  execution_mode: string;
  active_provider: string;
  providers: ProviderConfigItem[];
};

export type ProviderSwitchRequest = {
  execution_mode?: string;
  provider: string;
  api_key?: string | null;
  model?: string | null;
  base_url?: string | null;
};

export type ProviderOperationResponse = {
  success: boolean;
  provider: string;
  active_provider: string;
  configured: boolean;
  online: boolean;
  connected: boolean;
  model: string;
  status: ProviderRuntimeStatus;
  base_url?: string | null;
  api_key_masked?: string | null;
  last_tested_at?: string | null;
  latency_ms?: number | null;
  message: string;
};

export type HealthResponse = {
  status: string;
};

export type CacheStatsResponse = {
  hits: number;
  misses: number;
  entries: number;
  ttl_seconds: number;
  estimated_api_calls_saved: number;
  llm_calls: number;
  average_cache_response_time_ms: number;
  average_llm_response_time_ms: number;
};

export type MissionErrorKind = "backend-offline" | "provider-missing" | "network-error" | "provider-error" | "timeout";

export type MissionError = {
  kind: MissionErrorKind;
  title: string;
  message: string;
};

export type MissionMessage = {
  id: string;
  role: "user" | "orion";
  content: string;
  insight?: OrionInsight;
  error?: MissionError;
  createdAt: number;
};

export type ProviderState = "groq" | "gemini" | "ollama" | "offline";

export type AppPage = "mission-control" | "mission-logs" | "mission-status" | "control-center" | "about-orion" | "settings";

export type SystemHealth = {
  backendOnline: boolean;
  decisionEngineReady: boolean;
  cacheOperational: boolean;
};

export type UiSettings = {
  animationsEnabled: boolean;
  defaultProvider: ProviderState;
  developerMode: boolean;
  theme: "deep-space";
};
