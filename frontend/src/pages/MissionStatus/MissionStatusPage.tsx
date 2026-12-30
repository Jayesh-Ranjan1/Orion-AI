import { Activity, Database, Route, ShieldCheck } from "lucide-react";

import GlassCard from "../../components/GlassCard/GlassCard";
import SystemStatus from "../../components/SystemStatus/SystemStatus";
import type { CacheStatsResponse, ProviderState, SystemHealth } from "../../types/mission";

type MissionStatusPageProps = {
  providerState: ProviderState;
  health: SystemHealth;
  cacheStats?: CacheStatsResponse;
};

export default function MissionStatusPage({ providerState, health, cacheStats }: MissionStatusPageProps) {
  const cards = [
    { title: "Routing Priority", value: "Local -> Cache -> LLM", icon: Route },
    { title: "Cache Hit Ratio", value: cacheStats ? `${cacheStats.hits}/${cacheStats.hits + cacheStats.misses || 0}` : "0/0", icon: Database },
    { title: "Engine", value: health.decisionEngineReady ? "Ready" : "Waiting", icon: ShieldCheck },
    { title: "Relay", value: providerState === "offline" ? "Offline" : "Connected", icon: Activity },
  ];

  return (
    <div className="mx-auto w-full max-w-6xl space-y-6">
      <div>
        <p className="text-[0.68rem] uppercase tracking-[0.28em] text-zinc-500">Telemetry</p>
        <h2 className="mt-2 text-3xl font-semibold text-zinc-50">Mission Status</h2>
      </div>
      <SystemStatus providerState={providerState} health={health} cacheStats={cacheStats} />
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {cards.map((card) => {
          const Icon = card.icon;
          return (
            <GlassCard key={card.title} className="p-5">
              <Icon className="h-5 w-5 text-orion-purple" aria-hidden="true" />
              <p className="mt-5 text-[0.65rem] uppercase tracking-[0.22em] text-zinc-500">{card.title}</p>
              <p className="mt-2 text-xl font-semibold text-zinc-50">{card.value}</p>
            </GlassCard>
          );
        })}
      </div>
    </div>
  );
}