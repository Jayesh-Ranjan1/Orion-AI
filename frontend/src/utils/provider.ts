import type { ProviderState } from "../types/mission";

export function providerStateFromName(providerName: string, connected = true): ProviderState {
  if (!connected) {
    return "offline";
  }

  const normalizedProvider = providerName.toLowerCase();
  if (normalizedProvider.includes("ollama")) return "ollama";
  if (normalizedProvider.includes("hugging")) return "huggingface";

  if (normalizedProvider.includes("gemini")) {
    return "gemini";
  }

  if (normalizedProvider.includes("groq")) {
    return "groq";
  }

  if (normalizedProvider.includes("grok")) {
    return "grok";
  }

  return "offline";
}

export function providerLabel(providerState: ProviderState): string {
  const labels: Record<ProviderState, string> = {
    groq: "Groq",
    grok: "Grok",
    gemini: "Gemini",
    ollama: "Ollama",
    huggingface: "Hugging Face",
    offline: "Offline",
  };

  return labels[providerState];
}

export function providerTone(providerState: ProviderState): string {
  const tones: Record<ProviderState, string> = {
    groq: "border-emerald-400/45 bg-emerald-400/10 text-emerald-100",
    grok: "border-orion-purple/50 bg-orion-purple/10 text-purple-100",
    gemini: "border-orion-blue/50 bg-orion-blue/10 text-blue-100",
    ollama: "border-teal-300/45 bg-teal-400/10 text-teal-100",
    huggingface: "border-amber-300/45 bg-amber-400/10 text-amber-100",
    offline: "border-orion-red/50 bg-orion-red/10 text-red-100",
  };

  return tones[providerState];
}
