// Purpose: render the Orion AI Operating System frontend shell.

import { AnimatePresence, motion } from "framer-motion";
import { lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";

import SpaceBackground from "./components/Background/SpaceBackground";
import Header from "./components/Header/Header";
import MissionReportPanel from "./components/MissionReportPanel/MissionReportPanel";
import NavigationDrawer from "./components/NavigationDrawer/NavigationDrawer";
import MissionControl from "./pages/MissionControl";
import {
  clearCache,
  authenticate,
  readHistory,
  readConversations,
  renameConversation,
  deleteConversation,
  type ConversationSummary,
  reviewConversation,
  saveToMemory,
  type DraftReview,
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
  return <section aria-label="Memory Vault" className="flex shrink-0 flex-wrap items-center gap-3 px-4 py-1 text-xs text-zinc-200">
    {config && <>
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={config.enabled} disabled={busy}
          onChange={e => void save(e.target.checked, config.days)} />
        Memory Vault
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
  const [history, setHistory] = useState<MissionMessage[]>([]);
  const [recents, setRecents] = useState<ConversationSummary[]>([]);
  const [olderAvailable, setOlderAvailable] = useState(false);
  const [conversationBusy, setConversationBusy] = useState(false);
  const [conversation, setConversation] = useState(() => crypto.randomUUID().replace(/-/g, ""));
  const [vaultRevision, setVaultRevision] = useState(0);
  const [review, setReview] = useState<DraftReview>();
  const [approved, setApproved] = useState<Record<number, string>>({});
  const [saveBusy, setSaveBusy] = useState(false);
  const [saveError, setSaveError] = useState("");
  const reviewDialog = useRef<HTMLDialogElement>(null);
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
        const latest = await readConversations();
        if (live) { setRecents(latest); setOlderAvailable(latest.length === 50); setRole(currentRole); }
      } catch {
        if (live) setLoginError("Cannot connect to Orion. Check the backend and reload.");
      }
    }
    void bootstrap();
    return () => { live = false; };
  }, []);

  async function refreshRecents(cursor?: ConversationSummary) {
    const data = await readConversations(cursor);
    setRecents(current => cursor ? [...current, ...data.filter(row => !current.some(c => c.id === row.id))] : data);
    setOlderAvailable(data.length === 50);
  }

  async function changeConversation(action: () => Promise<void>) {
    setConversationBusy(true);
    setSaveError("");
    try { await action(); }
    catch { setSaveError("Could not update conversations. Please retry."); }
    finally { setConversationBusy(false); }
  }

  function openConversation(id: string) {
    void changeConversation(async () => {
      const turns = await readHistory(id);
      setConversation(id);
      setMessages(turns);
      setSelectedInsight(undefined);
      setPrompt("");
      setActivePage("mission-control");
      setDrawerOpen(false);
    });
  }

  useEffect(() => {
    if (review && !reviewDialog.current?.open) reviewDialog.current?.showModal();
  }, [review]);

  async function openSave() {
    setSaveBusy(true);
    setSaveError("");
    try {
      setApproved({});
      setReview(await reviewConversation(conversation));
    } catch { setSaveError("No saved turns are available for memory review."); }
    finally { setSaveBusy(false); }
  }

  async function confirmSave() {
    if (!review) return;
    setSaveBusy(true);
    setSaveError("");
    try {
      await saveToMemory(conversation, review.revision, approved);
      setVaultRevision(value => value + 1);
      setReview(undefined);
    } catch { setSaveError("Could not save these points. Reopen the review and retry."); }
    finally { setSaveBusy(false); }
  }

  async function tryLocalExtraction() {
    setSaveBusy(true);
    setSaveError("");
    try {
      setReview(await reviewConversation(conversation, true));
    } catch {
      setSaveError("Local extraction could not finish. Any existing suggestions are still available.");
    } finally { setSaveBusy(false); }
  }

  function newConversation() {
    setConversation(crypto.randomUUID().replace(/-/g, ""));
    setMessages([]);
    setPrompt("");
    setSaveError("");
    setSelectedInsight(undefined);
    setActivePage("mission-control");
    setDrawerOpen(false);
  }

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
    if (page === "mission-logs") void readHistory().then(setHistory).catch(() => setSaveError("Could not load Mission Logs."));
  }

  async function launchMission() {
    const trimmedPrompt = prompt.trim();

    if (!role || !trimmedPrompt || isLoading || conversationBusy) {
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
      const [result] = await Promise.all([sendMission(trimmedPrompt, extendedTimeout, conversation), sleep(1100)]);
      void refreshRecents().catch(() => setSaveError("Could not refresh Recents."));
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
        return <MissionLogsPage messages={history} onOpenMission={(id) => {
          setSelectedInsight(history.find(message => message.id === id)?.insight);
        }} />;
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
        recents={recents} olderAvailable={olderAvailable} selectedConversation={conversation}
        conversationBusy={conversationBusy || isLoading || saveBusy}
        onOpenConversation={openConversation}
        onMoreConversations={() => void changeConversation(() => refreshRecents(recents[recents.length - 1]))}
        onRenameConversation={(id, title) => void changeConversation(async () => {
          await renameConversation(id, title);
          await refreshRecents();
        })}
        onDeleteConversation={(id) => void changeConversation(async () => {
          await deleteConversation(id);
          if (conversation === id) newConversation();
          await refreshRecents();
        })}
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
        onSave={() => void openSave()} onNew={newConversation}
        canSave={activePage === "mission-control" && messages.some(message => message.role === "orion" && !message.error)}
        busy={isLoading || saveBusy || conversationBusy}
        admin={admin} onAccount={() => void accountAction()}
        providerState={providerState}
        selectedProvider={selectedProvider}
        onOpenDrawer={() => setDrawerOpen(true)}
        onSelectProvider={(provider) => setSettings((currentSettings) => ({ ...currentSettings, defaultProvider: provider }))}
      />
      {saveError && !review && <p role="alert" className="px-4 py-1 text-sm text-red-200">{saveError}</p>}
      {review && <dialog ref={reviewDialog} onClose={() => setReview(undefined)}
        className="m-auto max-h-[85dvh] w-[min(34rem,calc(100%-2rem))] overflow-y-auto rounded-lg border border-purple-400/30 bg-zinc-950 p-4 text-zinc-100 backdrop:bg-black/70"
        aria-labelledby="save-conversation-title">
        <form onSubmit={e => { e.preventDefault(); void confirmSave(); }} className="space-y-3">
          <h2 id="save-conversation-title" className="text-lg font-semibold">Save to Memory</h2>
          <p className="text-sm text-zinc-300">History is already saved. Review points from the latest {review.turn_count} turns and select what to keep in the Memory Vault.</p>
          <p className="text-xs text-zinc-400">
            {review.extraction.method === "RULES" ? "Deterministic rules" : review.extraction.model ?? "Local Ollama"}
            {" · "}{review.extraction.latency_ms} ms{" · "}
            {review.extraction.tokens
              ? `${review.extraction.tokens.prompt_eval_count ?? "Unknown"} in / ${review.extraction.tokens.eval_count ?? "Unknown"} out`
              : "Token counts not reported"}
          </p>
          {!review.points.length && <div className="space-y-2 text-sm text-zinc-300" role="status">
            <p>{review.extraction.status === "UNAVAILABLE"
              ? "Local extraction was unavailable. No memory points will be saved."
              : "No useful memory points found. The transcript is still available in Recents."}</p>
          </div>}
          {review.extraction.method === "RULES" && <button type="button" disabled={saveBusy}
              className="underline disabled:opacity-50" onClick={() => void tryLocalExtraction()}>
              {saveBusy ? "Checking local model..." : "Find more points with Ollama"}
            </button>}
          {review.points.map(point => <div key={point.id} className="space-y-1 border-t border-white/10 pt-2">
            <label className="flex items-start gap-2 text-sm">
              <input type="checkbox" checked={point.id in approved} disabled={saveBusy} onChange={e => {
                const checked = e.target.checked;
                setApproved(current => {
                  const next = { ...current };
                  if (checked) next[point.id] = point.value;
                  else delete next[point.id];
                  return next;
                });
              }} />
              <span className="break-words">{point.kind} · Turn {point.turn + 1}: {point.value}
                {point.source === "local_selection" && <span className="block text-xs text-zinc-400">Selected by local model</span>}
              </span>
            </label>
            {point.id in approved && <input aria-label={`Edit memory point ${point.id + 1}`} value={approved[point.id]}
              onChange={e => setApproved({ ...approved, [point.id]: e.target.value })} required minLength={2}
              maxLength={240} className="w-full rounded border border-white/20 bg-zinc-900 p-2 text-sm" />}
          </div>)}
          {saveError && <p role="alert" className="text-sm text-red-200">{saveError}</p>}
          <div className="flex justify-end gap-4">
            <button type="button" onClick={() => setReview(undefined)} disabled={saveBusy}>Cancel</button>
            <button type="submit" disabled={saveBusy || !Object.keys(approved).length}
              className="rounded border border-[#F5C46A]/40 px-3 py-2 disabled:opacity-40">Save selected</button>
          </div>
        </form>
      </dialog>}
      {loginOpen && <form aria-label="Administrator sign in" className="absolute right-3 top-16 z-40 grid w-72 gap-3 rounded-lg border border-white/10 bg-zinc-950 p-4" onSubmit={e => { e.preventDefault(); void accountAction(); }}>
        <label className="grid gap-2 text-sm">Administrator password
          <input autoFocus type="password" autoComplete="current-password" maxLength={512} required value={password}
            onChange={e => setPassword(e.target.value)} className="rounded border border-white/20 bg-black p-2" />
        </label>
        <div className="flex justify-end gap-4"><button type="button" onClick={() => { setLoginOpen(false); setPassword(""); setLoginError(""); }}>Cancel</button>
          <button disabled={authBusy} type="submit">Sign in</button></div>
      </form>}
      {loginError && <p role="alert" className="relative z-30 text-center text-sm text-red-200">{loginError}</p>}
      {activePage === "mission-control" && role && <ConversationMemory key={`${role}-${vaultRevision}`} />}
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
