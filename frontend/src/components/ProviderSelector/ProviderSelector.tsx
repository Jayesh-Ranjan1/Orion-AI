import { ChevronDown, Cpu } from "lucide-react";

import type { ProviderState } from "../../types/mission";
import { providerLabel, providerTone } from "../../utils/provider";

type ProviderSelectorProps = {
  activeProvider: ProviderState;
  selectedProvider: ProviderState;
  onSelectProvider: (provider: ProviderState) => void;
};

const providerOptions: ProviderState[] = ["groq", "gemini", "grok", "ollama"];

export default function ProviderSelector({ activeProvider, selectedProvider, onSelectProvider }: ProviderSelectorProps) {
  return (
    <label className="group relative flex min-w-0 items-center gap-3 rounded-2xl border border-white/10 bg-white/[0.055] px-3 py-2 shadow-[0_12px_40px_rgba(0,0,0,0.24)] backdrop-blur-xl focus-within:ring-2 focus-within:ring-orion-purple/50">
      <Cpu className="h-4 w-4 shrink-0 text-orion-purple" aria-hidden="true" />
      <span className="hidden text-[0.65rem] uppercase tracking-[0.22em] text-zinc-500 lg:block">Provider</span>
      <select
        value={selectedProvider}
        onChange={(event) => onSelectProvider(event.target.value as ProviderState)}
        className="min-w-24 appearance-none bg-transparent pr-7 text-sm font-medium text-zinc-100 outline-none"
        aria-label="Preferred provider"
      >
        {providerOptions.map((provider) => (
          <option key={provider} value={provider} className="bg-zinc-950 text-zinc-100">
            {providerLabel(provider)}{provider === activeProvider ? " (active)" : ""}
          </option>
        ))}
      </select>
      <ChevronDown className="pointer-events-none absolute right-3 h-4 w-4 text-zinc-500" aria-hidden="true" />
      <span className={`hidden rounded-full border px-2 py-1 text-[0.65rem] font-medium sm:inline ${providerTone(activeProvider)}`}>
        {providerLabel(activeProvider)} Live
      </span>
    </label>
  );
}
