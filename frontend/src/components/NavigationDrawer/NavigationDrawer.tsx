import { AnimatePresence, motion } from "framer-motion";
import { Activity, Code2, Info, LayoutDashboard, ScrollText, Settings, SlidersHorizontal, X } from "lucide-react";

import OmLogo from "../OmLogo/OmLogo";
import type { AppPage, CacheStatsResponse, ProviderState, SystemHealth } from "../../types/mission";
import { providerLabel } from "../../utils/provider";

const drawerItems: Array<{ id: AppPage; label: string; caption: string; icon: typeof ScrollText }> = [
  { id: "mission-control", label: "Mission Control", caption: "Launch and observe", icon: LayoutDashboard },
  { id: "mission-logs", label: "Mission Logs", caption: "Recent conversations", icon: ScrollText },
  { id: "mission-status", label: "Mission Status", caption: "Runtime readiness", icon: Activity },
  { id: "control-center", label: "Control Center", caption: "System telemetry", icon: SlidersHorizontal },
  { id: "about-orion", label: "About Orion", caption: "Architecture and mission", icon: Info },
  { id: "settings", label: "Settings", caption: "Interface controls", icon: Settings },
];

type NavigationDrawerProps = {
  admin: boolean;
  isOpen: boolean;
  activePage: AppPage;
  providerState: ProviderState;
  health: SystemHealth;
  cacheStats?: CacheStatsResponse;
  developerMode: boolean;
  onToggleDeveloperMode: () => void;
  onClose: () => void;
  onNavigate: (page: AppPage) => void;
};

export default function NavigationDrawer({
  admin,
  isOpen,
  activePage,
  providerState,
  health,
  cacheStats,
  developerMode,
  onToggleDeveloperMode,
  onClose,
  onNavigate,
}: NavigationDrawerProps) {
  return (
    <AnimatePresence>
      {isOpen ? (
        <>
          <motion.button
            type="button"
            aria-label="Close navigation drawer"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-40 bg-black/45 backdrop-blur-sm"
            onClick={onClose}
          />
          <motion.aside
            initial={{ x: -360, opacity: 0.7 }}
            animate={{ x: 0, opacity: 1 }}
            exit={{ x: -360, opacity: 0 }}
            transition={{ duration: 0.32, ease: "easeOut" }}
            className="fixed inset-x-3 bottom-3 z-50 max-h-[88vh] overflow-hidden rounded-[2rem] border border-white/10 bg-[#080914]/90 shadow-[0_30px_120px_rgba(0,0,0,0.58)] backdrop-blur-2xl sm:inset-y-3 sm:left-3 sm:right-auto sm:w-[22rem]"
            role="dialog"
            aria-label="Orion navigation drawer"
          >
            <div className="flex h-full flex-col p-4">
              <div className="flex items-center justify-between gap-3">
                <div className="flex min-w-0 items-center gap-3">
                  <div className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl border border-[#F5C46A]/24 bg-[#F5C46A]/8 shadow-[0_0_40px_rgba(245,196,106,0.14)]">
                    <OmLogo size="sm" />
                  </div>
                  <div className="min-w-0">
                    <p className="text-sm font-semibold uppercase tracking-[0.28em] text-[#F5C46A]">Orion</p>
                    <p className="truncate text-xs text-zinc-500">THE AI OPERATING SYSTEM</p>
                  </div>
                </div>
                <button type="button" onClick={onClose} className="grid h-10 w-10 shrink-0 place-items-center rounded-2xl border border-white/10 text-zinc-400 transition hover:text-zinc-50 focus:outline-none focus:ring-2 focus:ring-[#F5C46A]/50" aria-label="Close drawer">
                  <X className="h-4 w-4" aria-hidden="true" />
                </button>
              </div>

              <nav className="mt-6 space-y-2" aria-label="Orion navigation">
                {drawerItems.filter(item => admin || ["mission-control", "mission-logs", "about-orion"].includes(item.id)).map((item) => {
                  const Icon = item.icon;
                  const isActive = activePage === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => onNavigate(item.id)}
                      className={`flex w-full items-center gap-3 rounded-2xl border px-3 py-3 text-left transition focus:outline-none focus:ring-2 focus:ring-[#F5C46A]/50 ${
                        isActive ? "border-[#F5C46A]/35 bg-[#F5C46A]/10 text-zinc-50" : "border-transparent text-zinc-400 hover:border-white/10 hover:bg-white/[0.055] hover:text-zinc-50"
                      }`}
                    >
                      <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                      <span className="min-w-0">
                        <span className="block text-sm font-medium">{item.label}</span>
                        <span className="block text-xs text-zinc-500">{item.caption}</span>
                      </span>
                    </button>
                  );
                })}
              </nav>

              {admin && <div className="mt-auto space-y-3 pt-5">
                <button
                  type="button"
                  onClick={onToggleDeveloperMode}
                  className="flex w-full items-center justify-between rounded-2xl border border-white/10 bg-white/[0.045] px-3 py-3 text-left text-sm text-zinc-300 transition hover:border-white/20 focus:outline-none focus:ring-2 focus:ring-[#F5C46A]/50"
                >
                  <span className="flex items-center gap-3"><Code2 className="h-4 w-4" aria-hidden="true" /> Developer Mode</span>
                  <span className={`rounded-full px-2 py-1 text-xs ${developerMode ? "bg-emerald-400/10 text-emerald-200" : "bg-white/10 text-zinc-400"}`}>{developerMode ? "On" : "Off"}</span>
                </button>
                <div className="rounded-2xl border border-white/10 bg-white/[0.045] p-3 text-xs text-zinc-400">
                  <div className="flex justify-between gap-3"><span>Backend</span><span>{health.backendOnline ? "Online" : "Offline"}</span></div>
                  <div className="mt-2 flex justify-between gap-3"><span>Provider</span><span>{providerLabel(providerState)}</span></div>
                  <div className="mt-2 flex justify-between gap-3"><span>Cache</span><span>{health.cacheOperational ? `${cacheStats?.entries ?? 0} entries` : "Unknown"}</span></div>
                  <div className="mt-2 flex justify-between gap-3"><span>Version</span><span>v1.0 RC</span></div>
                </div>
              </div>}
            </div>
          </motion.aside>
        </>
      ) : null}
    </AnimatePresence>
  );
}
