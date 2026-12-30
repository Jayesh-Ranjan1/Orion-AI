import { Activity, Boxes, Cpu, Database, HardDrive, Sparkles } from "lucide-react";

import GlassCard from "../../components/GlassCard/GlassCard";
import SystemStatus from "../../components/SystemStatus/SystemStatus";
import type { CacheStatsResponse, ProviderState, ProviderStatusResponse, SystemHealth } from "../../types/mission";
import { providerLabel } from "../../utils/provider";

type ControlCenterPageProps = {
  providerState: ProviderState;
  providerStatus?: ProviderStatusResponse;
  cacheStats?: CacheStatsResponse;
  health: SystemHealth;
};

function Stat({ label, value, icon: Icon }: { label: string; value: string | number; icon: typeof Cpu }) {
  return (
    <GlassCard className="p-4">
      <div className="flex items-center gap-3">
        <span className="grid h-11 w-11 place-items-center rounded-2xl border border-orion-purple/35 bg-orion-purple/15 text-purple-100">
          <Icon className="h-5 w-5" aria-hidden="true" />
        </span>
        <div>
          <p className="text-[0.65rem] uppercase tracking-[0.22em] text-zinc-500">{label}</p>
          <p className="mt-1 text-lg font-semibold text-zinc-50">{value}</p>
        </div>
      </div>
    </GlassCard>
  );
}

export default function ControlCenterPage({ providerState, providerStatus, cacheStats, health }: ControlCenterPageProps) {
  return (
    <div className="mx-auto w-full max-w-6xl space-y-6">
      <div>
        <p className="text-[0.68rem] uppercase tracking-[0.28em] text-zinc-500">Operations Dashboard</p>
        <h2 className="mt-2 text-3xl font-semibold text-zinc-50">Control Center</h2>
      </div>

      <SystemStatus providerState={providerState} health={health} cacheStats={cacheStats} />

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <Stat label="Current Provider" value={providerStatus?.current_provider ?? providerLabel(providerState)} icon={Sparkles} />
        <Stat label="Cache Entries" value={cacheStats?.entries ?? 0} icon={Database} />
        <Stat label="API Calls Saved" value={cacheStats?.estimated_api_calls_saved ?? 0} icon={Activity} />
        <Stat label="Memory Usage" value="Browser managed" icon={HardDrive} />
      </div>

      <GlassCard className="p-5" ariaLabel="Provider status">
        <div className="grid gap-4 lg:grid-cols-3">
          <div className="lg:col-span-2">
            <p className="text-[0.65rem] uppercase tracking-[0.22em] text-zinc-500">Provider Status</p>
            <h3 className="mt-2 text-xl font-semibold text-zinc-50">{providerStatus?.current_provider ?? "Unknown"}</h3>
            <p className="mt-3 text-sm leading-7 text-zinc-400">
              Orion reads active provider configuration from the backend. Runtime provider switching remains governed by environment configuration.
            </p>
          </div>
          <div className="rounded-2xl border border-white/10 bg-white/[0.04] p-4">
            <p className="text-sm text-zinc-400">Model</p>
            <p className="mt-2 break-words text-lg font-semibold text-zinc-50">{providerStatus?.model ?? "Unknown"}</p>
            <p className="mt-4 text-sm text-zinc-400">Connected</p>
            <p className="mt-2 text-lg font-semibold text-zinc-50">{providerStatus?.connected ? "Yes" : "No"}</p>
          </div>
        </div>
      </GlassCard>

      <div className="grid gap-4 md:grid-cols-3">
        {[
          { name: "OpenRouter", state: "Future Relay" },
          { name: "Claude", state: "Future Provider" },
          { name: "Ollama", state: "Local Runtime" },
        ].map((provider) => (
          <GlassCard key={provider.name} className="p-4">
            <Boxes className="h-5 w-5 text-zinc-400" aria-hidden="true" />
            <p className="mt-4 text-lg font-semibold text-zinc-50">{provider.name}</p>
            <p className="mt-1 text-sm text-zinc-500">{provider.state}</p>
          </GlassCard>
        ))}
      </div>
    </div>
  );
}