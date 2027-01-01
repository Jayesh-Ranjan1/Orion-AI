// Purpose: isolate FastAPI communication for the frontend.

import axios, { AxiosError } from "axios";

import type {
  CacheStatsResponse,
  ChatResponse,
  HealthResponse,
  MissionError,
  ProviderConfigResponse,
  ProviderOperationResponse,
  ProviderStatusResponse,
  ProviderSwitchRequest,
} from "../types/mission";

const apiClient = axios.create({
  baseURL: import.meta.env.VITE_ORION_API_URL ?? "",
  timeout: 30000,
  headers: { "X-Orion-Request": "1" },
});

export async function sessionRole(): Promise<"admin" | "visitor"> {
  return (await apiClient.get("/auth/session")).data.role;
}

export async function updateMemory(enabled: boolean, days: number) {
  await apiClient.put("/memory", { enabled, days });
}

export async function readMemory(): Promise<{ enabled: boolean; days: number }> {
  return (await apiClient.get("/memory")).data;
}

export type MemoryPoint = { id: number; kind: string; value: string; turn_id: number; updated_at: number; conflict: boolean };

export async function readMemoryPoints(before?: number): Promise<MemoryPoint[]> {
  return (await apiClient.get("/memory/items", { params: { before } })).data;
}

export async function changeMemoryPoint(id: number, value?: string) {
  if (value === undefined) await apiClient.delete(`/memory/items/${id}`);
  else await apiClient.put(`/memory/items/${id}`, { value });
}

export async function authenticate(password?: string) {
  await apiClient.post(password === undefined ? "/auth/logout" : "/auth/login", password === undefined ? {} : { password });
}

export type ConversationSummary = { id: string; title: string; created_at: number; updated_at: number };

export async function readConversations(cursor?: ConversationSummary): Promise<ConversationSummary[]> {
  return (await apiClient.get("/history/conversations", {
    params: cursor ? { before: cursor.updated_at, before_id: cursor.id } : undefined,
  })).data;
}

export async function renameConversation(id: string, title: string) {
  await apiClient.put(`/history/conversations/${id}`, { title });
}

export async function deleteConversation(id: string) {
  await apiClient.delete(`/history/conversations/${id}`);
}

export async function readHistory(conversation?: string): Promise<import("../types/mission").MissionMessage[]> {
  const path = conversation ? `/history/conversations/${conversation}` : "/history";
  const { data } = await apiClient.get<(ChatResponse & { id: number; createdAt: number; prompt: string })[]>(path);
  return data.flatMap(turn => [
    { id: turn.id + "-u", role: "user" as const, createdAt: turn.createdAt, content: turn.prompt },
    { id: turn.id + "-o", role: "orion" as const, createdAt: turn.createdAt, content: turn.response, insight: turn.orion_insight },
  ]);
}

type ErrorPayload = {
  detail?: string;
};

export type DraftReview = {
  revision: string; turn_count: number;
  points: { id: number; kind: string; value: string; turn: number; source: "rules" | "local_selection" }[];
  extraction: {
    method: "RULES" | "OLLAMA"; status: "FOUND" | "NO_POINTS" | "UNAVAILABLE"; latency_ms: number;
    model: string | null; tokens: { prompt_eval_count?: number; eval_count?: number } | null;
  };
};

export async function reviewConversation(conversation_id: string, use_local = false): Promise<DraftReview> {
  return (await apiClient.post("/history/review", { conversation_id, use_local }, { timeout: 130000 })).data;
}

export async function saveToMemory(conversation_id: string, revision: string, selected: Record<number, string>) {
  await apiClient.post("/history/save", { conversation_id, revision, selected });
}

export async function sendMission(message: string, local = false, conversation_id = "default"): Promise<ChatResponse> {
  const response = await apiClient.post<ChatResponse>("/chat", { message, conversation_id }, local ? { timeout: 130000 } : undefined);

  return response.data;
}

export async function getHealth(): Promise<HealthResponse> {
  const response = await apiClient.get<HealthResponse>("/health");

  return response.data;
}

export async function getProviderStatus(): Promise<ProviderStatusResponse> {
  const response = await apiClient.get<ProviderStatusResponse>("/provider/status");

  return response.data;
}

export async function getProviderConfig(): Promise<ProviderConfigResponse> {
  const response = await apiClient.get<ProviderConfigResponse>("/provider/config");

  return response.data;
}

export async function getOllamaModels(signal: AbortSignal): Promise<string[]> {
  const response = await apiClient.get<{ models: string[] }>("/provider/ollama/models", { signal });
  return response.data.models;
}

export type LocalPolicy = { preferences: Record<string, string>; visitor_models: string[]; fallback: string; max_model_gib: number };
export type LocalCatalog = { policy: LocalPolicy; inventory: Record<string, {installed: boolean; size?: number; parameters?: string}> };

export async function getLocalCatalog(signal: AbortSignal): Promise<LocalCatalog> {
  return (await apiClient.get<LocalCatalog>("/provider/local-policy", { signal })).data;
}

export async function saveLocalPolicy(policy: LocalPolicy) {
  await apiClient.put("/provider/local-policy", policy);
}

export async function testProviderConnection(request: ProviderSwitchRequest): Promise<ProviderOperationResponse> {
  const response = await apiClient.post<ProviderOperationResponse>("/provider/test", request, request.provider === "ollama" ? { timeout: 130000 } : undefined);

  return response.data;
}

export async function switchProvider(request: ProviderSwitchRequest): Promise<ProviderOperationResponse> {
  const response = await apiClient.post<ProviderOperationResponse>("/provider/switch", request, request.provider === "ollama" ? { timeout: 130000 } : undefined);

  return response.data;
}

export async function getCacheStats(): Promise<CacheStatsResponse> {
  const response = await apiClient.get<CacheStatsResponse>("/cache/stats");

  return response.data;
}

export async function clearCache(): Promise<void> {
  await apiClient.delete("/cache");
}

export function toMissionError(error: unknown): MissionError {
  if (!axios.isAxiosError(error)) {
    return {
      kind: "network-error",
      title: "Network Error",
      message: "Orion could not complete the mission. Please try again.",
    };
  }

  const axiosError = error as AxiosError<ErrorPayload>;

  if (axiosError.code === "ECONNABORTED") {
    return {
      kind: "timeout",
      title: "Timeout",
      message: "The relay window expired before Orion received a response.",
    };
  }

  if (!axiosError.response) {
    return {
      kind: "backend-offline",
      title: "Backend Offline",
      message: "Mission Control cannot reach the Orion backend.",
    };
  }

  if (axiosError.response.status === 503) {
    return {
      kind: "provider-missing",
      title: "Missing API Key",
      message: "The selected provider is not configured yet. Local missions still work.",
    };
  }

  if (axiosError.response.status === 502) {
    return {
      kind: "provider-error",
      title: "Provider Offline",
      message: "The configured provider did not complete the mission. Please try again later.",
    };
  }

  return {
    kind: "network-error",
    title: "Network Error",
    message: axiosError.response.data?.detail ?? "Mission Control received an unexpected signal from Orion.",
  };
}
