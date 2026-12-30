import { motion } from "framer-motion";

import ChatWindow from "../components/ChatWindow/ChatWindow";
import InputBar from "../components/InputBar/InputBar";
import type { MissionMessage, OrionInsight } from "../types/mission";

type MissionControlProps = {
  messages: MissionMessage[];
  prompt: string;
  isLoading: boolean;
  loadingMessage: string;
  onPromptChange: (value: string) => void;
  onLaunch: () => void;
  onOpenReport: (insight: OrionInsight) => void;
};

export default function MissionControl({ messages, prompt, isLoading, loadingMessage, onPromptChange, onLaunch, onOpenReport }: MissionControlProps) {
  const hasMessages = messages.length > 0 || isLoading;

  return (
    <section className="mx-auto flex h-full min-h-0 w-full max-w-5xl flex-col overflow-hidden py-2 sm:py-4" aria-label="Mission Control">
      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.42, ease: "easeOut" }}
        className={`shrink-0 text-center [@media(max-height:500px)]:hidden ${hasMessages ? "pb-4" : "pb-6 pt-8 sm:pt-12"}`}
      >
        <p className="text-[0.68rem] font-medium uppercase tracking-[0.42em] text-[#F5C46A]/90 sm:text-xs">Mission Control</p>
        <h2 className="mt-3 text-3xl font-semibold tracking-tight text-zinc-50 sm:text-5xl">Command Orion with precision.</h2>
        <p className="mx-auto mt-3 max-w-2xl text-sm leading-6 text-zinc-400 sm:text-base">Ask, compute, reason, and inspect every route Orion takes.</p>
      </motion.div>

      <div className="min-h-0 flex-1 rounded-[2rem] border border-white/10 bg-[#090914]/42 shadow-[0_24px_110px_rgba(0,0,0,0.28)] backdrop-blur-xl">
        <ChatWindow messages={messages} isLoading={isLoading} loadingMessage={loadingMessage} onOpenReport={onOpenReport} />
      </div>

      <div className="z-20 shrink-0 pt-3 sm:pt-4">
        <div className="mx-auto max-w-4xl">
          <InputBar value={prompt} isLoading={isLoading} onChange={onPromptChange} onSubmit={onLaunch} />
        </div>
      </div>
    </section>
  );
}
