// Purpose: render the Orion AI Operating System frontend shell.

import { AnimatePresence, motion } from "framer-motion";
import { lazy, Suspense, useCallback, useEffect, useState } from "react";

import SpaceBackground from "./components/Background/SpaceBackground";
import Header from "./components/Header/Header";
import MissionReportPanel from "./components/MissionReportPanel/MissionReportPanel";
import NavigationDrawer from "./components/NavigationDrawer/NavigationDrawer";
import MissionControl from "./pages/MissionControl";
import {
  clearCache,
  authenticate,
  readHistory,
  readMemory,
  readMemoryPoints,
  changeMemoryPoint,
  type MemoryPoint,
  updateMemory,
  sessionRole,
  getCacheStats,
  getHealth,
  getProviderConfig,
  getProviderStatus,
  sendMission,
  switchProvider as switchRuntimeProvider,
  testProviderConnection,
  toMissionError,
} from "./services/api";
import type {
  AppPage,
  CacheStatsResponse,
  MissionMessage,
  OrionInsight,
  ProviderConfigResponse,
  ProviderOperationResponse,
  ProviderState,
  ProviderStatusResponse,
  ProviderSwitchRequest,
  SystemHealth,
  UiSettings,
} from "./types/mission";
import { providerStateFromName } from "./utils/provider";

const MissionLogsPage = lazy(() => import("./pages/MissionLogs/MissionLogsPage"));
const MissionStatusPage = lazy(() => import("./pages/MissionStatus/MissionStatusPage"));
const ControlCenterPage = lazy(() => import("./pages/ControlCenter/ControlCenterPage"));
const SettingsPage = lazy(() => import("./pages/Settings/SettingsPage"));
const AboutOrionPage = lazy(() => import("./pages/AboutOrion/AboutOrionPage"));

const relayMessages = ["Attuning Orion...", "Reading the mission path...", "Selecting the quietest route..."];

const initialHealth: SystemHealth = {
  backendOnline: false,
  decisionEngineReady: false,
  cacheOperational: false,
};

const initialSettings: UiSettings = {
  animationsEnabled: true,
  defaultProvider: "groq",
  developerMode: false,
  theme: "deep-space",
};

function createId() {
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function sleep(ms: number) {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

function readSettings(): UiSettings {
  const storedSettings = window.localStorage.getItem("orion-ui-settings");
  if (!storedSettings) {
    return initialSettings;
  }

  try {
    const saved = { ...initialSettings, ...JSON.parse(storedSettings) } as UiSettings;
    if (!["ollama", "gemini", "groq", "offline"].includes(saved.defaultProvider)) {
      saved.defaultProvider = "ollama";
    }
    return saved;
  } catch {
    return initialSettings;
  }
}

function PageFallback() {
  return (
    <div className="mx-auto grid min-h-[42vh] w-full max-w-5xl place-items-center rounded-[2rem] border border-white/10 bg-[#141024]/50 text-sm text-zinc-400 backdrop-blur-xl">
      Loading Orion module...
    </div>
  );
}

function ConversationMemory() {
  const [config, setConfig] = useState<{ enabled: boolean; days: number }>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const [points, setPoints] = useState<MemoryPoint[]>();
  const [editing, setEditing] = useState<number>();
  const [draft, setDraft] = useState("");
  const [more, setMore] = useState(false);
  async function load(before?: number) {
    setBusy(true);
    setError(false);
    try {
      const rows = await readMemoryPoints(before);
      setPoints(current => before === undefined ? rows : [...(current ?? []), ...rows]);
      setMore(rows.length === 50);
    } catch { setError(true); }
    finally { setBusy(false); }
  }
  async function change(id: number, value?: string) {
    setBusy(true);
    setError(false);
    try {
      await changeMemoryPoint(id, value);
      setEditing(undefined);
      await load();
    } catch { setError(true); }
    finally { setBusy(false); }
  }
  useEffect(() => {
    let active = true;
    readMemory().then(value => { if (active) setConfig(value); })
      .catch(() => { if (active) setError(true); });
    return () => { active = false; };
  }, []);
  async function save(enabled: boolean, days: number) {
    setBusy(true);
    setError(false);
    try {
      await updateMemory(enabled, days);
      setConfig({ enabled, days: enabled ? days : 1 });
      if (!enabled) { setPoints(undefined); setEditing(undefined); }
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }
  return <section aria-label="Conversation memory" className="flex shrink-0 flex-wrap items-center gap-3 px-4 py-1 text-xs text-zinc-200">
    {config && <>
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={config.enabled} disabled={busy}
          onChange={e => void save(e.target.checked, config.days)} />
        Conversation memory
      </label>
      {config.enabled && <>
        <button type="button" disabled={busy} className="underline"
          onClick={() => { if (points) setPoints(undefined); else void load(); }}>
          {points ? "Hide saved points" : "Saved points"}
        </button>
        <label>Retention <select className="bg-zinc-950" value={config.days} disabled={busy}
          onChange={e => void save(true, Number(e.target.value))}>
          {[1, 2, 3, 4, 5, 6, 7].map(days => <option key={days} value={days}>{days} {days === 1 ? "day" : "days"}</option>)}
        </select></label>
        <button type="button" disabled={busy} className="underline" onClick={() => void save(false, 1)}>Delete memory and turn off</button>
      </>}
    </>}
    {points && <div className="max-h-56 w-full space-y-2 overflow-y-auto rounded border border-white/10 bg-zinc-950 p-2">
      {!points.length && <p>No saved points.</p>}
      {points.map(point => <div key={point.id} className="grid gap-1 border-b border-white/10 pb-2">
        <p className="capitalize text-purple-200">{point.kind} · Turn #{point.turn_id} · {new Date(point.updated_at).toLocaleString()}{point.conflict ? " · Conflict" : ""}</p>
        {editing === point.id ? <form className="flex flex-wrap gap-2" onSubmit={e => { e.preventDefault(); void change(point.id, draft); }}>
          <input aria-label="Correct memory point" required minLength={2} maxLength={240}
            className="min-w-0 grow border border-white/20 bg-zinc-900 p-1" value={draft} onChange={e => setDraft(e.target.value)} />
          <button disabled={busy} className="underline">Save</button>
          <button type="button" onClick={() => setEditing(undefined)} className="underline">Cancel</button>
        </form> : <>
          <p className="break-words">{point.value}</p>
          <div className="flex gap-3">
            <button disabled={busy} className="underline" onClick={() => { setDraft(point.value); setEditing(point.id); }}>Correct</button>
            <button disabled={busy} className="underline" onClick={() => void change(point.id)}>Delete</button>
          </div>
        </>}
      </div>)}
      {more && <button disabled={busy} className="underline" onClick={() => void load(points[points.length - 1]?.id)}>Older points</button>}
    </div>}
    {error && <span role="status">Memory settings unavailable.</span>}
  </section>;
}

export default function App() {
  const [role, setRole] = useState<"admin" | "visitor" | undefined>();
  const admin = role === "admin";
  const [loginOpen, setLoginOpen] = useState(false);
  const [loginError, setLoginError] = useState("");
  const [password, setPassword] = useState("");
  const [authBusy, setAuthBusy] = useState(false);
  const [activePage, setActivePage] = useState<AppPage>("mission-control");
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [messages, setMessages] = useState<MissionMessage[]>([]);
  const [prompt, setPrompt] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [relayStep, setRelayStep] = useState(0);
  const [providerState, setProviderState] = useState<ProviderState>("offline");
  const [providerStatus, setProviderStatus] = useState<ProviderStatusResponse | undefined>();
  const [providerConfig, setProviderConfig] = useState<ProviderConfigResponse | undefined>();
  const [cacheStats, setCacheStats] = useState<CacheStatsResponse | undefined>();
  const [health, setHealth] = useState<SystemHealth>(initialHealth);
  const [settings, setSettings] = useState<UiSettings>(readSettings);
  const [isClearingCache, setIsClearingCache] = useState(false);
  const [selectedInsight, setSelectedInsight] = useState<OrionInsight | undefined>();

  const loadingMessage = relayMessages[relayStep];
  const selectedProvider = settings.defaultProvider;

  useEffect(() => {
    let live = true;
    async function bootstrap() {
      try {
        const currentRole = await sessionRole();
        const turns = await readHistory();
        if (live) { setMessages(turns); setRole(currentRole); }
      } catch {
        if (live) setLoginError("Cannot connect to Orion. Check the backend and reload.");
      }
    }
    void bootstrap();
    return () => { live = false; };
  }, []);

  async function accountAction() {
    if (!admin && !loginOpen) { setLoginError(""); setLoginOpen(true); return; }
    setAuthBusy(true);
    try {
      await authenticate(admin ? undefined : password);
      window.location.reload();
    } catch {
      setLoginError(admin ? "Sign-out failed. Please retry." : "Sign-in failed. Check your password or retry later.");
    } finally { setPassword(""); setAuthBusy(false); }
  }

  const refreshSystemState = useCallback(async () => {
    if (!admin) return;
    const [healthResult, providerResult, cacheResult, providerConfigResult] = await Promise.allSettled([
      getHealth(),
      getProviderStatus(),
      getCacheStats(),
      getProviderConfig(),
    ]);
    const backendOnline = healthResult.status === "fulfilled" && healthResult.value.status === "ok";
    const provider = providerResult.status === "fulfilled" ? providerResult.value : undefined;
    const cache = cacheResult.status === "fulfilled" ? cacheResult.value : undefined;
    const config = providerConfigResult.status === "fulfilled" ? providerConfigResult.value : undefined;
    const runtimeProvider = provider ? providerStateFromName(provider.current_provider, true) : "offline";

    setProviderStatus(provider);
    setProviderConfig(config);
    setProviderState(provider ? providerStateFromName(provider.current_provider, provider.connected) : "offline");
    if (runtimeProvider !== "offline") {
      setSettings((currentSettings) => ({ ...currentSettings, defaultProvider: runtimeProvider }));
    }
    setCacheStats(cache);
    setHealth({
      backendOnline,
      decisionEngineReady: backendOnline,
      cacheOperational: cacheResult.status === "fulfilled",
    });
  }, [admin]);

  useEffect(() => {
    void refreshSystemState();
    const intervalId = window.setInterval(() => {
      void refreshSystemState();
    }, 30000);

    return () => window.clearInterval(intervalId);
  }, [refreshSystemState]);

  useEffect(() => {
    window.localStorage.setItem("orion-ui-settings", JSON.stringify(settings));
  }, [settings]);

  useEffect(() => {
    if (!isLoading) {
      setRelayStep(0);
      return undefined;
    }

    const intervalId = window.setInterval(() => {
      setRelayStep((currentStep) => (currentStep + 1) % relayMessages.length);
    }, 680);

    return () => window.clearInterval(intervalId);
  }, [isLoading]);

  function handleNavigate(page: AppPage) {
    setActivePage(page);
    setDrawerOpen(false);
  }

  async function launchMission() {
    const trimmedPrompt = prompt.trim();

    if (!role || !trimmedPrompt || isLoading) {
      return;
    }

    const userMessage: MissionMessage = {
      id: createId(),
      role: "user",
      content: trimmedPrompt,
      createdAt: Date.now(),
    };

    setMessages((currentMessages) => [...currentMessages, userMessage]);
    setPrompt("");
    setIsLoading(true);
    setRelayStep(0);
    setActivePage("mission-control");

    try {
      const activeProvider = providerStatus?.current_provider.toLowerCase();
      const extendedTimeout = !admin || providerConfig?.execution_mode === "AUTOMATIC"
        || activeProvider === "ollama";
      const [result] = await Promise.all([sendMission(trimmedPrompt, extendedTimeout), sleep(1100)]);
      if (result.orion_insight.used_llm) {
        setProviderState(providerStateFromName(result.orion_insight.provider, true));
      }
      setMessages((currentMessages) => [
        ...currentMessages,
        {
          id: createId(),
          role: "orion",
          content: result.response,
          insight: result.orion_insight,
          createdAt: Date.now(),
        },
      ]);
      void refreshSystemState();
    } catch (error) {
      await sleep(650);
      const missionError = toMissionError(error);
      setProviderState("offline");
      setMessages((currentMessages) => [
        ...currentMessages,
        {
          id: createId(),
          role: "orion",
          content: missionError.message,
          error: missionError,
          createdAt: Date.now(),
        },
      ]);
    } finally {
      setIsLoading(false);
    }
  }

  async function handleClearCache() {
    setIsClearingCache(true);
    try {
      await clearCache();
      await refreshSystemState();
    } finally {
      setIsClearingCache(false);
    }
  }

  const handleTestProvider = useCallback((request: ProviderSwitchRequest): Promise<ProviderOperationResponse> => {
    return testProviderConnection(request);
  }, []);

  const handleSwitchProvider = useCallback(
    async (request: ProviderSwitchRequest): Promise<ProviderOperationResponse> => {
      const result = await switchRuntimeProvider(request);
      await refreshSystemState();
      if (result.success) {
        const runtimeProvider = providerStateFromName(result.active_provider, true);
        if (runtimeProvider !== "offline") {
          setSettings((currentSettings) => ({ ...currentSettings, defaultProvider: runtimeProvider }));
        }
      }
      return result;
    },
    [refreshSystemState],
  );

  function renderActivePage() {
    if (!admin && ["settings", "control-center", "mission-status"].includes(activePage)) return null;
    switch (activePage) {
      case "mission-control":
        return (
          <MissionControl
            messages={messages}
            prompt={prompt}
            isLoading={isLoading}
            loadingMessage={loadingMessage}
            onPromptChange={setPrompt}
            onLaunch={launchMission}
            onOpenReport={setSelectedInsight}
          />
        );
      case "mission-logs":
        return <MissionLogsPage messages={messages} onOpenMission={() => setActivePage("mission-control")} />;
      case "mission-status":
        return <MissionStatusPage providerState={providerState} health={health} cacheStats={cacheStats} />;
      case "control-center":
        return <ControlCenterPage providerState={providerState} providerStatus={providerStatus} cacheStats={cacheStats} health={health} />;
      case "settings":
        return (
          <SettingsPage
            settings={settings}
            providerStatus={providerStatus}
            providerConfig={providerConfig}
            onUpdateSettings={setSettings}
            onClearCache={handleClearCache}
            isClearingCache={isClearingCache}
            onRefreshProviderConfig={refreshSystemState}
            onTestProvider={handleTestProvider}
            onSwitchProvider={handleSwitchProvider}
          />
        );
      case "about-orion":
        return <AboutOrionPage />;
      default:
        return null;
    }
  }

  return (
    <main className="flex h-dvh flex-col overflow-hidden text-zinc-100">
      <SpaceBackground />
      <NavigationDrawer
        admin={admin}
        isOpen={drawerOpen}
        activePage={activePage}
        providerState={providerState}
        health={health}
        cacheStats={cacheStats}
        developerMode={settings.developerMode}
        onToggleDeveloperMode={() => setSettings((currentSettings) => ({ ...currentSettings, developerMode: !currentSettings.developerMode }))}
        onClose={() => setDrawerOpen(false)}
        onNavigate={handleNavigate}
      />
      <MissionReportPanel insight={selectedInsight} isOpen={Boolean(selectedInsight)} onClose={() => setSelectedInsight(undefined)} />
      <Header
        admin={admin} onAccount={() => void accountAction()}
        providerState={providerState}
        selectedProvider={selectedProvider}
        onOpenDrawer={() => setDrawerOpen(true)}
        onSelectProvider={(provider) => setSettings((currentSettings) => ({ ...currentSettings, defaultProvider: provider }))}
      />
      {loginOpen && <form aria-label="Administrator sign in" className="absolute right-3 top-16 z-40 grid w-72 gap-3 rounded-lg border border-white/10 bg-zinc-950 p-4" onSubmit={e => { e.preventDefault(); void accountAction(); }}>
        <label className="grid gap-2 text-sm">Administrator password
          <input autoFocus type="password" autoComplete="current-password" maxLength={512} required value={password}
            onChange={e => setPassword(e.target.value)} className="rounded border border-white/20 bg-black p-2" />
        </label>
        <div className="flex justify-end gap-4"><button type="button" onClick={() => { setLoginOpen(false); setPassword(""); setLoginError(""); }}>Cancel</button>
          <button disabled={authBusy} type="submit">Sign in</button></div>
      </form>}
      {loginError && <p role="alert" className="relative z-30 text-center text-sm text-red-200">{loginError}</p>}
      {activePage === "mission-control" && role && <ConversationMemory key={role} />}
      <div className={`relative z-10 min-h-0 flex-1 px-3 pb-3 pt-3 sm:px-6 sm:pb-5 sm:pt-4 ${activePage === "mission-control" ? "overflow-hidden" : "overflow-y-auto"}`}>
        <AnimatePresence mode="wait">
          <motion.div
            className="h-full"
            key={activePage}
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: settings.animationsEnabled ? 0.24 : 0 }}
          >
            <Suspense fallback={<PageFallback />}>{renderActivePage()}</Suspense>
          </motion.div>
        </AnimatePresence>
      </div>
    </main>
  );
}
