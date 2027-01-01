import { AnimatePresence, motion } from "framer-motion";
import {
  Activity,
  AlertTriangle,
  Binary,
  BrainCircuit,
  CheckCircle2,
  Clock3,
  Cpu,
  Gauge,
  GitBranch,
  Layers3,
  Route,
  Satellite,
  ShieldCheck,
  Sparkles,
  Timer,
  X,
  Zap,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

import type { ExecutionTimelineEvent, OrionInsight } from "../../types/mission";

type MissionReportPanelProps = {
  insight?: OrionInsight;
  isOpen: boolean;
  onClose: () => void;
};

type MetricCardProps = {
  label: string;
  value: string;
  icon: LucideIcon;
  tone?: "gold" | "purple" | "blue" | "green" | "red";
};

type DetailRowProps = {
  label: string;
  value: string;
  icon: LucideIcon;
};

const toneClasses = {
  gold: "border-[#F5C46A]/20 bg-[#F5C46A]/[0.065] text-[#F5C46A]",
  purple: "border-[#8B5CF6]/20 bg-[#8B5CF6]/[0.075] text-purple-200",
  blue: "border-[#2563EB]/20 bg-[#2563EB]/[0.075] text-blue-200",
  green: "border-[#10B981]/20 bg-[#10B981]/[0.075] text-emerald-200",
  red: "border-[#EF4444]/25 bg-[#EF4444]/[0.08] text-red-200",
};

function formatMs(value?: number | null) {
  return `${Math.max(0, Math.round(value ?? 0))} ms`;
}

function formatCount(value?: number | null) {
  return `${Math.max(0, Math.round(value ?? 0))}`;
}

function formatMode(value?: string | null) {
  return value ? value.replace(/_/g, " ") : "Not reported";
}

function executionTone(type?: string) {
  if (type === "LOCAL") {
    return "green" as const;
  }
  if (type === "LLM") {
    return "purple" as const;
  }
  return "blue" as const;
}

function statusTone(status?: string) {
  if (status === "FAILED") {
    return "red" as const;
  }
  if (status === "RECOVERED") {
    return "gold" as const;
  }
  return "green" as const;
}

function MetricCard({ label, value, icon: Icon, tone = "gold" }: MetricCardProps) {
  return (
    <div className={`rounded-2xl border p-4 ${toneClasses[tone]}`}>
      <div className="flex items-center gap-2 text-current/80">
        <Icon className="h-4 w-4" aria-hidden="true" />
        <p className="text-[0.62rem] uppercase tracking-[0.2em]">{label}</p>
      </div>
      <p className="mt-3 text-lg font-semibold text-zinc-50">{value}</p>
    </div>
  );
}

function DetailRow({ label, value, icon: Icon }: DetailRowProps) {
  return (
    <div className="flex items-start gap-3 rounded-2xl border border-white/10 bg-white/[0.045] p-4">
      <div className="grid h-9 w-9 shrink-0 place-items-center rounded-xl border border-[#F5C46A]/15 bg-[#F5C46A]/10 text-[#F5C46A]">
        <Icon className="h-4 w-4" aria-hidden="true" />
      </div>
      <div className="min-w-0">
        <p className="text-[0.62rem] uppercase tracking-[0.2em] text-zinc-500">{label}</p>
        <p className="mt-1 break-words text-sm font-medium leading-6 text-zinc-100">{value}</p>
      </div>
    </div>
  );
}

function Badge({ label, tone = "gold" }: { label: string; tone?: keyof typeof toneClasses }) {
  return <span className={`rounded-full border px-3 py-1 text-[0.68rem] font-medium ${toneClasses[tone]}`}>{label}</span>;
}

function TimelineItem({ event }: { event: ExecutionTimelineEvent }) {
  return (
    <li className="relative grid gap-3 pl-10">
      <div className="absolute left-0 top-1 grid h-7 w-7 place-items-center rounded-full border border-[#F5C46A]/25 bg-[#0D0B18] text-[0.72rem] font-semibold text-[#F5C46A] shadow-[0_0_24px_rgba(245,196,106,0.12)]">
        {event.step_number}
      </div>
      <div className="rounded-2xl border border-white/10 bg-white/[0.045] p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-zinc-50">{event.component}</h3>
          <div className="flex flex-wrap gap-2">
            <Badge label={event.execution_type} tone={executionTone(event.execution_type)} />
            <Badge label={formatMode(event.status)} tone={statusTone(event.status)} />
          </div>
        </div>
        <p className="mt-2 text-sm leading-6 text-zinc-400">{event.description}</p>
        <div className="mt-3 flex items-center gap-2 text-xs text-zinc-500">
          <Timer className="h-3.5 w-3.5" aria-hidden="true" />
          {formatMs(event.duration_ms)}
        </div>
      </div>
    </li>
  );
}

function ChipList({ items, emptyLabel }: { items?: string[] | null; emptyLabel: string }) {
  const visibleItems = items?.filter(Boolean) ?? [];

  if (visibleItems.length === 0) {
    return <p className="text-sm text-zinc-500">{emptyLabel}</p>;
  }

  return (
    <div className="flex flex-wrap gap-2">
      {visibleItems.map((item) => (
        <Badge key={item} label={formatMode(item)} tone="purple" />
      ))}
    </div>
  );
}

export default function MissionReportPanel({ insight, isOpen, onClose }: MissionReportPanelProps) {
  const metrics = insight?.performance_metrics;
  const trace = insight?.execution_trace;
  const tokenAnalytics = insight?.token_analytics;
  const timeline = insight?.execution_timeline ?? [];
  const provider = insight?.provider ?? trace?.provider_selected ?? "Not reported";
  const fallbackUsed = insight?.fallback_used || Boolean(trace?.fallbacks?.length);

  return (
    <AnimatePresence>
      {isOpen && insight ? (
        <>
          <motion.button
            type="button"
            aria-label="Close Mission Report"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-40 bg-black/45 backdrop-blur-sm"
            onClick={onClose}
          />
          <motion.aside
            initial={{ x: 460, opacity: 0.75 }}
            animate={{ x: 0, opacity: 1 }}
            exit={{ x: 460, opacity: 0 }}
            transition={{ duration: 0.32, ease: "easeOut" }}
            className="mission-scroll fixed inset-0 z-50 overflow-y-auto border-l border-white/10 bg-[#080914]/92 p-4 shadow-[-30px_0_120px_rgba(0,0,0,0.55)] backdrop-blur-2xl sm:left-auto sm:w-[31rem] sm:p-5 lg:w-[34rem]"
            role="dialog"
            aria-label="Mission Report"
          >
            <div className="flex items-start justify-between gap-4">
              <div>
                <p className="text-[0.65rem] uppercase tracking-[0.24em] text-[#F5C46A]">Decision Process</p>
                <h2 className="mt-2 text-2xl font-semibold text-zinc-50">Mission Report</h2>
                <p className="mt-2 break-all text-xs text-zinc-500">{insight.execution_id ?? trace?.execution_id ?? "Execution ID not recorded"}</p>
              </div>
              <button
                type="button"
                onClick={onClose}
                className="grid h-10 w-10 place-items-center rounded-2xl border border-white/10 text-zinc-400 transition hover:text-zinc-50 focus:outline-none focus:ring-2 focus:ring-[#F5C46A]/50"
                aria-label="Close report"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>

            <div className="mt-5 rounded-3xl border border-[#F5C46A]/15 bg-gradient-to-br from-[#F5C46A]/10 via-white/[0.035] to-[#8B5CF6]/10 p-5 shadow-[0_0_80px_rgba(124,58,237,0.12)]">
              <div className="flex flex-wrap gap-2">
                <Badge label={formatMode(insight.reasoning_mode) || insight.intent} tone={insight.used_llm ? "purple" : "green"} />
                <Badge label={formatMode(insight.execution_method ?? (insight.used_llm ? "LLM" : "Local"))} tone={insight.used_llm ? "purple" : "green"} />
              </div>
              <p className="mt-4 text-sm leading-7 text-zinc-200">{insight.reasoning_explanation ?? insight.reason}</p>
            </div>

            <div className="mt-4 grid grid-cols-2 gap-3">
              <MetricCard label="Total Time" value={formatMs(metrics?.total_execution_time_ms ?? insight.response_time_ms)} icon={Clock3} tone="gold" />
              <MetricCard label="Local Time" value={formatMs(metrics?.local_computation_time_ms)} icon={Zap} tone="green" />
              <MetricCard label="LLM Time" value={formatMs(metrics?.llm_execution_time_ms ?? insight.provider_time_ms)} icon={Satellite} tone="purple" />
              <MetricCard label="Inference" value={insight.used_llm ? "Used" : insight.actual_tokens ? "Avoided" : "Not reported"} icon={ShieldCheck} tone="blue" />
            </div>

            <section className="mt-5 rounded-3xl border border-white/10 bg-white/[0.035] p-4">
              <div className="mb-4 flex items-center justify-between gap-3">
                <div>
                  <p className="text-[0.65rem] uppercase tracking-[0.22em] text-zinc-500">Execution Timeline</p>
                  <h3 className="mt-1 text-base font-semibold text-zinc-50">Chronological Route</h3>
                </div>
                <Activity className="h-5 w-5 text-[#F5C46A]" aria-hidden="true" />
              </div>
              {timeline.length > 0 ? (
                <ol className="space-y-3">
                  {timeline.map((event) => (
                    <TimelineItem key={`${event.step_number}-${event.component}`} event={event} />
                  ))}
                </ol>
              ) : (
                <p className="rounded-2xl border border-white/10 bg-black/10 p-4 text-sm text-zinc-500">Timeline telemetry was not reported for this response.</p>
              )}
            </section>

            <section className="mt-5 grid gap-3">
              <DetailRow label="Intent" value={insight.intent} icon={Route} />
              <DetailRow label="Handler" value={insight.handler} icon={Cpu} />
              <DetailRow label="Provider Used" value={provider} icon={Sparkles} />
              {insight.routing_latency_ms != null && <DetailRow label="Routing latency" value={`${insight.routing_latency_ms} ms`} icon={Timer} />}
              {insight.retrieval_latency_ms != null && <DetailRow label="Retrieval latency" value={`${insight.retrieval_latency_ms} ms`} icon={Timer} />}
              {insight.inference_latency_ms != null && <DetailRow label="Inference round trip" value={`${insight.inference_latency_ms} ms`} icon={Timer} />}
              {insight.retrieved_at && <DetailRow label="Retrieved" value={new Date(insight.retrieved_at).toLocaleString()} icon={Clock3} />}
              <DetailRow label="Answer confidence" value="Not measured" icon={Gauge} />
              {insight.memory_status && <DetailRow label="Memory" value={insight.memory_status} icon={BrainCircuit} />}
              {insight.memory_retrieval_ms != null && <DetailRow label="Memory retrieval"
                value={`${insight.memory_retrieval_ms} ms · ${insight.memory_hits} hits · ${insight.memory_stored_points} stored points · ${insight.memory_context_bytes} context bytes`} icon={BrainCircuit} />}
              {insight.response_cache_hits != null && <DetailRow label="Response cache lookups"
                value={`${insight.response_cache_hits} hits · ${insight.response_cache_misses} misses`} icon={Binary} />}
              {insight.memory_items?.map(item => <DetailRow key={item.id} label={`User ${item.kind}`}
                value={`Turn #${item.turn_id} · ${new Date(item.updated_at).toLocaleString()}${item.conflict ? " · Conflict detected" : ""}`} icon={BrainCircuit} />)}
              {!!insight.memory_recent_turns?.length && <DetailRow label="Recent context"
                value={insight.memory_recent_turns.map(turn => `Turn #${turn}`).join(", ")} icon={Clock3} />}
              {insight.actual_tokens && <DetailRow label="Measured tokens" value={`${insight.actual_tokens.prompt_eval_count ?? "Unknown"} in / ${insight.actual_tokens.eval_count ?? "Unknown"} out`} icon={Binary} />}
              {insight.context_optimization?.map((context, index) => <div className="grid gap-2" key={index}>
                <DetailRow label="Context selection"
                  value={`${context.classification} · ${context.method} · ${context.optimization_latency_ms} ms`} icon={Layers3} />
                <DetailRow label="Context size"
                  value={`${context.original_context_bytes} → ${context.optimized_context_bytes} bytes · ${context.reserved_output_tokens} output tokens reserved`} icon={Binary} />
                <DetailRow label="Estimated input tokens"
                  value={`${context.original_input_estimated_tokens} → ${context.optimized_input_estimated_tokens}`} icon={Gauge} />
                <DetailRow label="Measured input savings"
                  value={context.measured_input_tokens_saved == null ? "No paired baseline" : `${context.measured_input_tokens_saved} tokens`} icon={Gauge} />
              </div>)}
              {insight.web_sources?.filter(source => source.url.startsWith("https://")).map(source =>
                <a key={source.url} className="break-all text-sm text-purple-200 underline"
                  href={source.url} target="_blank" rel="noopener noreferrer">{source.title}</a>
              )}
              <DetailRow label="Mode" value={formatMode(insight.execution_mode)} icon={Route} />
              <DetailRow label="Task" value={formatMode(insight.task_type ?? insight.intent)} icon={BrainCircuit} />
              <DetailRow label="Model" value={insight.selected_model ?? "None reported"} icon={Cpu} />
              <DetailRow label="Execution" value={["local", "ollama", "cache"].includes(provider.toLowerCase()) ? "Local" : "External"} icon={Satellite} />
              {insight.local_executions?.map((stage, index) => (
                <DetailRow key={index} label={formatMode(stage.category)}
                  value={`${stage.status} · ${stage.model ?? "No generation"} · ${stage.latency_ms} ms. ${stage.reason}${stage.usage.eval_count !== undefined ? ` Tokens: ${stage.usage.prompt_eval_count ?? "?"} in / ${stage.usage.eval_count} out.` : ""}`} icon={Route} />
              ))}
              {!insight.local_executions?.length && insight.routing_reason && <DetailRow label="Selection" value={insight.routing_reason} icon={Route} />}
              <DetailRow label="Fallback Status" value={fallbackUsed ? "Fallback path recorded" : "No fallback required"} icon={fallbackUsed ? AlertTriangle : CheckCircle2} />
              <DetailRow label="Cache Status" value={insight.cache_status} icon={Binary} />
            </section>

            <section className="mt-5 rounded-3xl border border-white/10 bg-white/[0.035] p-4">
              <div className="flex items-center gap-2 text-[#F5C46A]">
                <GitBranch className="h-4 w-4" aria-hidden="true" />
                <p className="text-[0.65rem] uppercase tracking-[0.22em]">Execution Tree</p>
              </div>
              <div className="mt-4 space-y-4">
                <div>
                  <p className="mb-2 text-xs uppercase tracking-[0.18em] text-zinc-500">Execution Order</p>
                  <ChipList items={insight.execution_order} emptyLabel="No ordered task list reported." />
                </div>
                <div>
                  <p className="mb-2 text-xs uppercase tracking-[0.18em] text-zinc-500">Components Used</p>
                  <ChipList items={trace?.components_executed ?? [insight.response_source]} emptyLabel="No component trace reported." />
                </div>
                <div>
                  <p className="mb-2 text-xs uppercase tracking-[0.18em] text-zinc-500">CRE Modules Used</p>
                  <ChipList items={trace?.cre_modules_used ?? (insight.reasoning_module ? [insight.reasoning_module] : null)} emptyLabel="No CRE module was used." />
                </div>
              </div>
            </section>

            <section className="mt-5 rounded-3xl border border-white/10 bg-white/[0.035] p-4">
              <div className="flex items-center gap-2 text-[#F5C46A]">
                <Layers3 className="h-4 w-4" aria-hidden="true" />
                <p className="text-[0.65rem] uppercase tracking-[0.22em]">Performance Metrics</p>
              </div>
              <div className="mt-4 grid grid-cols-2 gap-3 text-sm">
                <DetailRow label="Local Tasks" value={formatCount(metrics?.local_tasks ?? insight.local_tasks)} icon={Zap} />
                <DetailRow label="LLM Tasks" value={formatCount(metrics?.llm_tasks ?? insight.llm_tasks)} icon={BrainCircuit} />
                <DetailRow label="Fallback Events" value={formatCount(metrics?.fallback_events)} icon={AlertTriangle} />
                <DetailRow label="Modules Executed" value={formatCount(metrics?.reasoning_modules_executed)} icon={Gauge} />
              </div>
            </section>

            <section className="mt-5 rounded-3xl border border-white/10 bg-white/[0.035] p-4">
              <div className="flex items-center gap-2 text-[#F5C46A]">
                <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                <p className="text-[0.65rem] uppercase tracking-[0.22em]">Prompt Estimates</p>
              </div>
              <div className="mt-4 grid grid-cols-2 gap-3 text-sm">
                <DetailRow label="Original Prompt" value={`${formatCount(tokenAnalytics?.original_prompt_size)} tokens`} icon={Route} />
                <DetailRow label="Optimized Prompt" value={`${formatCount(tokenAnalytics?.optimized_prompt_size)} tokens`} icon={Satellite} />
                <DetailRow label="Saved" value={`${formatCount(tokenAnalytics?.estimated_tokens_saved ?? metrics?.estimated_tokens_saved)} tokens`} icon={ShieldCheck} />
                <DetailRow label="Cost Saved" value={tokenAnalytics?.estimated_cost_saved == null ? "Pricing unavailable" : `$${tokenAnalytics.estimated_cost_saved.toFixed(4)}`} icon={Gauge} />
              </div>
            </section>
          </motion.aside>
        </>
      ) : null}
    </AnimatePresence>
  );
}
