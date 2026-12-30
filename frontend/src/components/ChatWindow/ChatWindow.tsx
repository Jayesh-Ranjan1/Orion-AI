import { AnimatePresence, motion } from "framer-motion";
import { useLayoutEffect, useRef } from "react";

import Loader from "../Loader/Loader";
import MessageBubble from "../MessageBubble/MessageBubble";
import type { MissionMessage, OrionInsight } from "../../types/mission";

type ChatWindowProps = {
  messages: MissionMessage[];
  isLoading: boolean;
  loadingMessage: string;
  onOpenReport: (insight: OrionInsight) => void;
};

export default function ChatWindow({ messages, isLoading, loadingMessage, onOpenReport }: ChatWindowProps) {
  const viewport = useRef<HTMLElement>(null);
  const followLatest = useRef(true);

  useLayoutEffect(() => {
    const element = viewport.current;
    if (element && followLatest.current) element.scrollTop = element.scrollHeight;
  }, [messages, isLoading]);

  const isEmpty = messages.length === 0 && !isLoading;

  return (
    <section ref={viewport} tabIndex={0}
      onScroll={(event) => {
        const { scrollTop, scrollHeight, clientHeight } = event.currentTarget;
        followLatest.current = scrollHeight - clientHeight - scrollTop <= 64;
      }}
      className="mission-scroll h-full min-h-0 overflow-y-auto overscroll-y-contain px-3 py-4 focus-visible:outline focus-visible:outline-1 focus-visible:outline-orion-purple sm:px-5 sm:py-5" aria-label="Mission conversation">
      <div className="flex min-h-full flex-col justify-end gap-5">
        {isEmpty ? (
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35 }}
            className="mx-auto my-auto w-full max-w-2xl rounded-[1.75rem] border border-[#F5C46A]/14 bg-white/[0.035] p-6 text-center shadow-[0_0_70px_rgba(245,196,106,0.06)]"
          >
            <p className="text-[0.68rem] uppercase tracking-[0.28em] text-[#F5C46A]">Awaiting Mission</p>
            <p className="mt-3 text-sm leading-7 text-zinc-400">Your command channel is ready. Local reasoning is attempted first; provider routing appears only when needed.</p>
          </motion.div>
        ) : null}

        <AnimatePresence initial={false}>
          {messages.map((message) => (
            <MessageBubble key={message.id} message={message} onOpenReport={onOpenReport} />
          ))}
        </AnimatePresence>

        {isLoading ? (
          <div className="flex justify-start">
            <Loader message={loadingMessage} />
          </div>
        ) : null}

      </div>
    </section>
  );
}
