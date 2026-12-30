import { AlertTriangle, CheckCircle2, Database, KeyRound, Loader2, Palette, PlugZap, Power, RefreshCw, Save, ShieldCheck, SlidersHorizontal, ToggleLeft } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import GlassCard from "../../components/GlassCard/GlassCard";
import LocalRoutingSettings from "./LocalRoutingSettings";
import { getOllamaModels } from "../../services/api";
import type {
  ProviderConfigItem,
  ProviderConfigResponse,
  ProviderOperationResponse,
  ProviderState,
  ProviderStatusResponse,
  ProviderSwitchRequest,
  UiSettings,
} from "../../types/mission";
import { providerLabel, providerTone } from "../../utils/provider";

type RuntimeProvider = Exclude<ProviderState, "offline">;

type SettingsPageProps = {
  settings: UiSettings;
  providerStatus?: ProviderStatusResponse;
  providerConfig?: ProviderConfigResponse;
  onUpdateSettings: (settings: UiSettings) => void;
  onClearCache: () => Promise<void>;
  isClearingCache: boolean;
  onRefreshProviderConfig: () => Promise<void>;
  onTestProvider: (request: ProviderSwitchRequest) => Promise<ProviderOperationResponse>;
  onSwitchProvider: (request: ProviderSwitchRequest) => Promise<ProviderOperationResponse>;
};

const providerOptions: RuntimeProvider[] = ["groq", "gemini", "grok", "ollama", "huggingface"];

function providerKey(providerName?: string): RuntimeProvider | undefined {
  const normalized = providerName?.toLowerCase() ?? "";
  if (normalized.includes("ollama")) return "ollama";
  if (normalized.includes("hugging")) return "huggingface";
  if (normalized.includes("gemini")) {
    return "gemini";
  }
  if (normalized.includes("groq")) {
    return "groq";
  }
  if (normalized.includes("grok")) {
    return "grok";
  }
  return undefined;
}

function findProviderConfig(providerConfig: ProviderConfigResponse | undefined, provider: RuntimeProvider): ProviderConfigItem | undefined {
  return providerConfig?.providers.find((item) => providerKey(item.provider) === provider);
}

function statusTone(status?: string) {
  switch (status) {
    case "ONLINE":
      return "border-emerald-400/40 bg-emerald-400/10 text-emerald-100";
    case "AUTH_ERROR":
    case "ERROR":
      return "border-red-400/40 bg-red-400/10 text-red-100";
    case "OFFLINE":
      return "border-amber-300/40 bg-amber-300/10 text-amber-100";
    default:
      return "border-white/10 bg-white/[0.04] text-zinc-300";
  }
}

function safeOperationMessage(result?: ProviderOperationResponse, fallback?: string) {
  if (result?.message) {
    return result.message;
  }
  return fallback ?? "Mission Control could not complete that provider operation.";
}

export default function SettingsPage({
  settings,
  providerStatus,
  providerConfig,
  onUpdateSettings,
  onClearCache,
  isClearingCache,
  onRefreshProviderConfig,
  onTestProvider,
  onSwitchProvider,
}: SettingsPageProps) {
  const activeRuntimeProvider = providerKey(providerConfig?.active_provider ?? providerStatus?.current_provider) ?? "groq";
  const [selectedProvider, setSelectedProvider] = useState<RuntimeProvider>(activeRuntimeProvider);
  const [apiKey, setApiKey] = useState("");
  const [model, setModel] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [operationResult, setOperationResult] = useState<ProviderOperationResponse | undefined>();
  const [operationError, setOperationError] = useState<string | undefined>();
  const [isTesting, setIsTesting] = useState(false);
  const [isSwitching, setIsSwitching] = useState(false);
  const [localModels, setLocalModels] = useState<string[]>([]);
  const [discoveryStatus, setDiscoveryStatus] = useState("");
  const [discoveryRevision, setDiscoveryRevision] = useState(0);
  const isOllama = selectedProvider === "ollama";
  const isSpace = selectedProvider === "huggingface";
  const [mode, setMode] = useState("MANUAL");
  useEffect(() => setMode(providerConfig?.execution_mode ?? "MANUAL"), [providerConfig?.execution_mode]);

  const selectedConfig = useMemo(
    () => findProviderConfig(providerConfig, selectedProvider),
    [providerConfig, selectedProvider],
  );

  useEffect(() => {
    setSelectedProvider(activeRuntimeProvider);
  }, [activeRuntimeProvider]);

  useEffect(() => {
    setApiKey("");
    setModel(selectedConfig?.model ?? "");
    setBaseUrl(selectedConfig?.base_url ?? "");
    setOperationResult(undefined);
    setOperationError(undefined);
  }, [selectedConfig?.model, selectedConfig?.base_url, selectedProvider]);

  useEffect(() => {
    if (!isOllama) return;
    const controller = new AbortController();
    setLocalModels([]);
    setDiscoveryStatus("Checking Ollama…");
    void getOllamaModels(controller.signal).then((models) => {
      if (controller.signal.aborted) return;
      setLocalModels(models);
      setDiscoveryStatus(models.length ? "Ollama available" : "No eligible local models installed");
    }).catch(() => {
      if (!controller.signal.aborted) setDiscoveryStatus("Ollama discovery unavailable");
    });
    return () => controller.abort();
  }, [isOllama, discoveryRevision]);

  const providerRequest: ProviderSwitchRequest = {
    execution_mode: mode,
    provider: selectedProvider,
    api_key: !isOllama && !isSpace && apiKey.trim() ? apiKey.trim() : null,
    model: model.trim() ? model.trim() : null,
    base_url: !isOllama && !isSpace && baseUrl.trim() ? baseUrl.trim() : null,
  };

  async function handleTestProvider() {
    setIsTesting(true);
    setOperationError(undefined);
    setOperationResult(undefined);
    try {
      const result = await onTestProvider(providerRequest);
      setOperationResult(result);
    } catch {
      setOperationError("Provider test failed. Check the backend connection and provider settings.");
    } finally {
      setIsTesting(false);
    }
  }

  async function handleSwitchProvider() {
    setIsSwitching(true);
    setOperationError(undefined);
    setOperationResult(undefined);
    try {
      const result = await onSwitchProvider(providerRequest);
      setOperationResult(result);
      await onRefreshProviderConfig();
    } catch {
      setOperationError("Provider switch failed. The current provider was not changed.");
    } finally {
      setIsSwitching(false);
    }
  }

  return (
    <div className="mx-auto w-full max-w-5xl space-y-6 pb-6">
      <div>
        <p className="text-[0.68rem] uppercase tracking-[0.28em] text-zinc-500">Preferences</p>
        <h2 className="mt-2 text-3xl font-semibold text-zinc-50">Settings</h2>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <GlassCard className="p-5">
          <Palette className="h-5 w-5 text-orion-purple" aria-hidden="true" />
          <h3 className="mt-4 text-lg font-semibold text-zinc-50">Theme</h3>
          <p className="mt-2 text-sm text-zinc-400">Deep Space is the active Orion interface theme.</p>
          <div className="mt-4 rounded-2xl border border-white/10 bg-white/[0.04] p-3 text-sm text-zinc-300">Deep Space</div>
        </GlassCard>

        <GlassCard className="p-5">
          <SlidersHorizontal className="h-5 w-5 text-orion-purple" aria-hidden="true" />
          <h3 className="mt-4 text-lg font-semibold text-zinc-50">Runtime Provider</h3>
          <p className="mt-2 text-sm text-zinc-400">The active backend provider is controlled by Developer Mode switching.</p>
          <div className={`mt-4 inline-flex items-center gap-2 rounded-full border px-3 py-2 text-xs font-semibold ${providerTone(activeRuntimeProvider)}`}>
            {providerLabel(activeRuntimeProvider)}
            <span className={`rounded-full border px-2 py-0.5 ${statusTone(providerStatus?.status)}`}>
              {providerStatus?.status ?? "UNKNOWN"}
            </span>
          </div>
        </GlassCard>

        <GlassCard className="p-5">
          <ToggleLeft className="h-5 w-5 text-orion-purple" aria-hidden="true" />
          <h3 className="mt-4 text-lg font-semibold text-zinc-50">Interface Controls</h3>
          <label className="mt-4 flex items-center justify-between gap-4 rounded-2xl border border-white/10 bg-white/[0.04] p-3 text-sm text-zinc-300">
            Animations
            <input
              type="checkbox"
              checked={settings.animationsEnabled}
              onChange={(event) => onUpdateSettings({ ...settings, animationsEnabled: event.target.checked })}
              className="h-5 w-5 accent-orion-purple"
            />
          </label>
          <label className="mt-3 flex items-center justify-between gap-4 rounded-2xl border border-white/10 bg-white/[0.04] p-3 text-sm text-zinc-300">
            Developer Mode
            <input
              type="checkbox"
              checked={settings.developerMode}
              onChange={(event) => onUpdateSettings({ ...settings, developerMode: event.target.checked })}
              className="h-5 w-5 accent-orion-purple"
            />
          </label>
        </GlassCard>

        <GlassCard className="p-5">
          <Database className="h-5 w-5 text-orion-purple" aria-hidden="true" />
          <h3 className="mt-4 text-lg font-semibold text-zinc-50">Cache Control</h3>
          <p className="mt-2 text-sm text-zinc-400">Clear the in-memory LLM response cache using the existing backend endpoint.</p>
          <button
            type="button"
            onClick={onClearCache}
            disabled={isClearingCache}
            className="mt-4 inline-flex items-center gap-2 rounded-2xl border border-orion-red/35 bg-orion-red/10 px-4 py-3 text-sm font-semibold text-red-100 transition hover:bg-orion-red/15 disabled:cursor-not-allowed disabled:opacity-60 focus:outline-none focus:ring-2 focus:ring-orion-red/50"
          >
            <Power className="h-4 w-4" aria-hidden="true" />
            {isClearingCache ? "Clearing..." : "Clear Cache"}
          </button>
        </GlassCard>
      </div>

      {settings.developerMode ? (
        <GlassCard className="overflow-hidden p-5" ariaLabel="Developer Mode provider switching">
          <div className="flex flex-col gap-4 border-b border-white/10 pb-5 md:flex-row md:items-start md:justify-between">
            <div>
              <div className="flex items-center gap-2 text-[#F5C46A]">
                <PlugZap className="h-5 w-5" aria-hidden="true" />
                <p className="text-[0.68rem] uppercase tracking-[0.28em]">Developer Mode</p>
              </div>
              <h3 className="mt-3 text-xl font-semibold text-zinc-50">Dynamic Provider Switching</h3>
              <p className="mt-2 max-w-2xl text-sm leading-6 text-zinc-400">
                Test and activate Gemini, Groq, or xAI/Grok at runtime. Failed tests do not replace the current provider.
              </p>
            </div>
            <button
              type="button"
              onClick={() => void onRefreshProviderConfig()}
              className="inline-flex items-center justify-center gap-2 rounded-2xl border border-white/10 bg-white/[0.055] px-4 py-3 text-sm font-semibold text-zinc-200 transition hover:border-[#F5C46A]/35 hover:text-[#F5C46A] focus:outline-none focus:ring-2 focus:ring-[#F5C46A]/45"
            >
              <RefreshCw className="h-4 w-4" aria-hidden="true" />
              Refresh
            </button>
          </div>

          <div className="mt-5 grid gap-5 lg:grid-cols-[0.9fr_1.1fr]">
            <div className="space-y-3">
              {providerOptions.map((provider) => {
                const item = findProviderConfig(providerConfig, provider);
                const isActive = activeRuntimeProvider === provider;
                return (
                  <button
                    type="button"
                    key={provider}
                    onClick={() => setSelectedProvider(provider)}
                    className={`w-full rounded-2xl border p-4 text-left transition focus:outline-none focus:ring-2 focus:ring-[#F5C46A]/45 ${
                      selectedProvider === provider ? "border-[#F5C46A]/45 bg-[#F5C46A]/10" : "border-white/10 bg-white/[0.035] hover:border-white/20"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-3">
                      <div>
                        <p className="text-sm font-semibold text-zinc-100">{providerLabel(provider)}</p>
                        <p className="mt-1 text-xs text-zinc-500">{item?.model ?? "Model not loaded"}</p>
                      </div>
                      <span className={`rounded-full border px-2.5 py-1 text-[0.68rem] font-semibold ${statusTone(item?.status)}`}>
                        {isActive ? "ACTIVE" : item?.status ?? "UNKNOWN"}
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>

            <div className="rounded-3xl border border-white/10 bg-black/20 p-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <label className="space-y-2 text-sm text-zinc-300">
                  Provider
                  <select
                    value={selectedProvider}
                    onChange={(event) => setSelectedProvider(event.target.value as RuntimeProvider)}
                    className="w-full rounded-2xl border border-white/10 bg-zinc-950/80 px-4 py-3 text-sm text-zinc-100 outline-none transition focus:border-[#F5C46A]/45 focus:ring-2 focus:ring-[#F5C46A]/30"
                    aria-label="Runtime provider"
                  >
                    {providerOptions.map((provider) => (
                      <option key={provider} value={provider} className="bg-zinc-950">
                        {providerLabel(provider)}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="space-y-2 text-sm text-zinc-300">
                  Model
                  {isOllama ? (
                    <select
                      value={model}
                      onChange={(event) => setModel(event.target.value)}
                      className="w-full rounded-2xl border border-white/10 bg-zinc-950 px-4 py-3 text-sm text-zinc-100 focus:ring-2 focus:ring-[#F5C46A]/30"
                    >
                      <option value="">Select an installed model</option>
                      {model && !localModels.includes(model) && <option value={model} disabled>{model} (not listed)</option>}
                      {localModels.map((item) => <option key={item} value={item}>{item}</option>)}
                    </select>
                  ) : <input
                    value={model}
                    readOnly={isSpace}
                    onChange={(event) => setModel(event.target.value)}
                    className="w-full rounded-2xl border border-white/10 bg-zinc-950/80 px-4 py-3 text-sm text-zinc-100 outline-none transition placeholder:text-zinc-600 focus:border-[#F5C46A]/45 focus:ring-2 focus:ring-[#F5C46A]/30"
                    placeholder="Provider model"
                  />}
                </label>
              </div>

              {isOllama ? (
                <div className="mt-4 flex flex-wrap items-center gap-3 text-sm text-teal-100">
                  <span>Local inference · No API key required</span>
                  <span role="status">{discoveryStatus}</span>
                  <button type="button" onClick={() => setDiscoveryRevision((revision) => revision + 1)} aria-label="Refresh installed models" title="Refresh installed models" className="rounded-md p-2 hover:bg-white/10 focus-visible:ring-2">
                    <RefreshCw className="h-4 w-4" aria-hidden="true" />
                  </button>
                </div>
              ) : isSpace ? <p className="mt-4 text-sm text-zinc-300">Private Space · Server credentials · Manual only</p> : <>
              <label className="mt-4 block space-y-2 text-sm text-zinc-300">
                API Key
                <div className="relative">
                  <KeyRound className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-500" aria-hidden="true" />
                  <input
                    type="password"
                    value={apiKey}
                    onChange={(event) => setApiKey(event.target.value)}
                    autoComplete="off"
                    className="w-full rounded-2xl border border-white/10 bg-zinc-950/80 px-11 py-3 text-sm text-zinc-100 outline-none transition placeholder:text-zinc-600 focus:border-[#F5C46A]/45 focus:ring-2 focus:ring-[#F5C46A]/30"
                    placeholder={selectedConfig?.api_key_masked ? `Configured: ${selectedConfig.api_key_masked}` : "Paste provider API key"}
                    aria-label="Provider API key"
                  />
                </div>
              </label>

              <label className="mt-4 block space-y-2 text-sm text-zinc-300">
                Base URL
                <input
                  value={baseUrl}
                  onChange={(event) => setBaseUrl(event.target.value)}
                  disabled={selectedProvider === "gemini"}
                  className="w-full rounded-2xl border border-white/10 bg-zinc-950/80 px-4 py-3 text-sm text-zinc-100 outline-none transition placeholder:text-zinc-600 disabled:cursor-not-allowed disabled:opacity-50 focus:border-[#F5C46A]/45 focus:ring-2 focus:ring-[#F5C46A]/30"
                  placeholder={selectedProvider === "gemini" ? "Gemini uses the Google API endpoint" : "Provider base URL"}
                />
              </label>
              </>}

              <div className="mt-5 grid gap-3 sm:grid-cols-2">
                <label className="col-span-full text-sm text-zinc-300">Execution mode
                  <select value={mode} onChange={e => setMode(e.target.value)} className="ml-3 rounded bg-zinc-950 p-2">
                    <option value="MANUAL">Manual</option><option value="AUTOMATIC">Automatic</option><option value="LOCAL_ONLY">Local only</option>
                  </select>
                </label>
                <button
                  type="button"
                  onClick={handleTestProvider}
                  disabled={isTesting || isSwitching}
                  className="inline-flex items-center justify-center gap-2 rounded-2xl border border-white/10 bg-white/[0.055] px-4 py-3 text-sm font-semibold text-zinc-100 transition hover:border-orion-purple/45 hover:bg-orion-purple/10 disabled:cursor-not-allowed disabled:opacity-60 focus:outline-none focus:ring-2 focus:ring-orion-purple/45"
                >
                  {isTesting ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <ShieldCheck className="h-4 w-4" aria-hidden="true" />}
                  Test Connection
                </button>
                <button
                  type="button"
                  onClick={handleSwitchProvider}
                  disabled={isTesting || isSwitching || (isOllama && !localModels.includes(model))}
                  className="inline-flex items-center justify-center gap-2 rounded-2xl border border-[#F5C46A]/35 bg-[#F5C46A]/12 px-4 py-3 text-sm font-semibold text-[#FFE3A3] shadow-[0_0_28px_rgba(245,196,106,0.12)] transition hover:bg-[#F5C46A]/18 disabled:cursor-not-allowed disabled:opacity-60 focus:outline-none focus:ring-2 focus:ring-[#F5C46A]/45"
                >
                  {isSwitching ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <Save className="h-4 w-4" aria-hidden="true" />}
                  Apply Runtime Switch
                </button>
              </div>

              {(operationResult || operationError) && (
                <div className={`mt-5 rounded-2xl border p-4 text-sm ${operationResult?.success ? statusTone("ONLINE") : statusTone(operationResult?.status ?? "ERROR")}`}>
                  <div className="flex items-start gap-3">
                    {operationResult?.success ? <CheckCircle2 className="mt-0.5 h-4 w-4" aria-hidden="true" /> : <AlertTriangle className="mt-0.5 h-4 w-4" aria-hidden="true" />}
                    <div>
                      <p className="font-semibold">{operationResult?.success ? "Provider Ready" : "Provider Not Changed"}</p>
                      <p className="mt-1 text-xs opacity-85">{operationError ?? safeOperationMessage(operationResult)}</p>
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>
          <LocalRoutingSettings />
        </GlassCard>
      ) : (
        <GlassCard className="p-5">
          <h3 className="text-lg font-semibold text-zinc-50">Developer Mode</h3>
          <p className="mt-2 text-sm leading-7 text-zinc-400">Enable Developer Mode to test and switch LLM providers at runtime.</p>
        </GlassCard>
      )}

      <GlassCard className="p-5">
        <h3 className="text-lg font-semibold text-zinc-50">About Orion</h3>
        <p className="mt-2 text-sm leading-7 text-zinc-400">Version v1.0.0 - React, TypeScript, Vite - FastAPI backend with Decision Engine, CRE, HRE, cache, and runtime provider switching.</p>
      </GlassCard>
    </div>
  );
}
