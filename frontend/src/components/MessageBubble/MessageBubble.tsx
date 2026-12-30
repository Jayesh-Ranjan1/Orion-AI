import { motion } from "framer-motion";
import { AlertTriangle, BrainCircuit, Bot, UserRound } from "lucide-react";

import type { MissionMessage, OrionInsight } from "../../types/mission";

type MessageBubbleProps = {
  message: MissionMessage;
  onOpenReport?: (insight: OrionInsight) => void;
};

export default function MessageBubble({ message, onOpenReport }: MessageBubbleProps) {
  const isUser = message.role === "user";

  return (
    <motion.article
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -8 }}
      transition={{ duration: 0.25, ease: "easeOut" }}
      className={`flex w-full gap-3 ${isUser ? "justify-end" : "justify-start"}`}
    >
      {!isUser ? (
        <div className="mt-1 hidden h-9 w-9 shrink-0 place-items-center rounded-2xl border border-[#F5C46A]/25 bg-[#F5C46A]/10 text-[#F5C46A] sm:grid">
          <Bot className="h-4 w-4" aria-hidden="true" />
        </div>
      ) : null}

      <div className={`min-w-0 max-w-[min(760px,94%)] ${isUser ? "items-end" : "items-start"}`}>
        <div
          className={`rounded-[1.45rem] border px-5 py-4 shadow-[0_18px_50px_rgba(0,0,0,0.26)] backdrop-blur-xl ${
            isUser
              ? "border-[#6D28D9]/35 bg-[#6D28D9]/15 text-white"
              : message.error
                ? "border-orion-red/45 bg-orion-red/10 text-red-100"
                : "border-white/10 bg-[#141024]/58 text-zinc-100"
          }`}
        >
          {message.error ? (
            <div className="flex gap-3">
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-orion-red" aria-hidden="true" />
              <div>
                <p className="font-semibold">{message.error.title}</p>
                <p className="mt-1 text-sm leading-6 text-red-100/80">{message.error.message}</p>
              </div>
            </div>
          ) : (
            <p className="whitespace-pre-wrap [overflow-wrap:anywhere] text-sm leading-7 sm:text-base">{message.content}</p>
          )}
        </div>

        {!isUser && message.insight && onOpenReport ? (
          <button
            type="button"
            onClick={() => onOpenReport(message.insight!)}
            className="mt-3 inline-flex items-center gap-2 rounded-full border border-[#F5C46A]/25 bg-[#F5C46A]/10 px-3 py-2 text-xs font-medium text-[#F5C46A] transition hover:bg-[#F5C46A]/15 focus:outline-none focus:ring-2 focus:ring-[#F5C46A]/50"
          >
            <BrainCircuit className="h-3.5 w-3.5" aria-hidden="true" />
            Decision Process
          </button>
        ) : null}
      </div>

      {isUser ? (
        <div className="mt-1 hidden h-9 w-9 shrink-0 place-items-center rounded-2xl border border-[#6D28D9]/35 bg-[#6D28D9]/15 text-purple-100 sm:grid">
          <UserRound className="h-4 w-4" aria-hidden="true" />
        </div>
      ) : null}
    </motion.article>
  );
}
