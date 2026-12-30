import { Clock3, ExternalLink, History } from "lucide-react";

import GlassCard from "../../components/GlassCard/GlassCard";
import type { MissionMessage } from "../../types/mission";

type MissionLogsPageProps = {
  messages: MissionMessage[];
  onOpenMission: (missionId: string) => void;
};

function formatTime(timestamp: number) {
  return new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit" }).format(timestamp);
}

export default function MissionLogsPage({ messages, onOpenMission }: MissionLogsPageProps) {
  const orionMessages = messages.filter((message) => message.role === "orion");

  return (
    <div className="mx-auto w-full max-w-6xl space-y-5">
      <div>
        <p className="text-[0.68rem] uppercase tracking-[0.28em] text-zinc-500">Recent Missions</p>
        <h2 className="mt-2 text-3xl font-semibold text-zinc-50">Mission Logs</h2>
      </div>

      <GlassCard className="p-3 sm:p-4" ariaLabel="Mission logs">
        <div className="mission-scroll max-h-[68vh] space-y-3 overflow-y-auto pr-1">
          {orionMessages.length === 0 ? (
            <div className="rounded-2xl border border-white/10 bg-white/[0.035] p-8 text-center text-sm text-zinc-400">
              No missions logged yet. Launch a mission to populate the archive.
            </div>
          ) : null}
          {orionMessages.map((message) => (
            <button
              key={message.id}
              type="button"
              onClick={() => onOpenMission(message.id)}
              className="flex w-full items-start gap-4 rounded-2xl border border-white/10 bg-white/[0.04] p-4 text-left transition hover:border-orion-purple/40 hover:bg-orion-purple/10 focus:outline-none focus:ring-2 focus:ring-orion-purple/50"
            >
              <span className="grid h-10 w-10 shrink-0 place-items-center rounded-2xl border border-orion-purple/35 bg-orion-purple/15 text-purple-100">
                <History className="h-4 w-4" aria-hidden="true" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-sm leading-6 text-zinc-100">{message.content}</span>
                <span className="mt-3 flex flex-wrap items-center gap-2 text-xs text-zinc-500">
                  <Clock3 className="h-3.5 w-3.5" aria-hidden="true" />
                  {formatTime(message.createdAt)}
                  <span className="rounded-full border border-white/10 px-2 py-1">{message.insight?.provider ?? "Local"}</span>
                  <span className="rounded-full border border-white/10 px-2 py-1">Cache {message.insight?.cache_status ?? "Bypassed"}</span>
                </span>
              </span>
              <ExternalLink className="mt-1 h-4 w-4 shrink-0 text-zinc-500" aria-hidden="true" />
            </button>
          ))}
        </div>
      </GlassCard>
    </div>
  );
}