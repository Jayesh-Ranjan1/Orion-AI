import { Activity, BrainCircuit, Database, Server } from "lucide-react";

import type { CacheStatsResponse, ProviderState, SystemHealth } from "../../types/mission";
import { providerLabel } from "../../utils/provider";

type SystemStatusProps = {
  providerState: ProviderState;
  health: SystemHealth;
  cacheStats?: CacheStatsResponse;
  compact?: boolean;
};

export default function SystemStatus({ providerState, health, cacheStats, compact = false }: SystemStatusProps) {
  const items = [
    { label: "Backend", value: health.backendOnline ? "Online" : "Offline", icon: Server, ok: health.backendOnline },
    { label: "Provider", value: providerState === "offline" ? "Offline" : `${providerLabel(providerState)} Connected`, icon: Activity, ok: providerState !== "offline" },
    { label: "Cache", value: health.cacheOperational ? `Operational${cacheStats ? ` · ${cacheStats.entries} entries` : ""}` : "Unknown", icon: Database, ok: health.cacheOperational },
    { label: "Decision Engine", value: health.decisionEngineReady ? "Ready" : "Waiting", icon: BrainCircuit, ok: health.decisionEngineReady },
  ];

  return (
    <div className={compact ? "space-y-2" : "grid gap-3 sm:grid-cols-2 xl:grid-cols-4"} aria-label="System status">
      {items.map((item) => {
        const Icon = item.icon;
        return (
          <div key={item.label} className="rounded-2xl border border-white/10 bg-white/[0.045] p-3 backdrop-blur-xl">
            <div className="flex items-center gap-3">
              <span className={`grid h-9 w-9 place-items-center rounded-xl border ${item.ok ? "border-emerald-400/35 bg-emerald-400/10 text-emerald-200" : "border-orion-red/35 bg-orion-red/10 text-red-200"}`}>
                <Icon className="h-4 w-4" aria-hidden="true" />
              </span>
              <div className="min-w-0">
                <p className="text-[0.65rem] uppercase tracking-[0.2em] text-zinc-500">{item.label}</p>
                <p className="truncate text-sm font-medium text-zinc-100">{item.value}</p>
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}