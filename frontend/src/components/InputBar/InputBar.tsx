import { motion } from "framer-motion";
import { Rocket } from "lucide-react";
import { FormEvent, KeyboardEvent, useRef } from "react";

type InputBarProps = {
  value: string;
  isLoading: boolean;
  onChange: (value: string) => void;
  onSubmit: () => void;
};

export default function InputBar({ value, isLoading, onChange, onSubmit }: InputBarProps) {
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onSubmit();
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      onSubmit();
    }
  }

  return (
    <motion.form
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      onSubmit={handleSubmit}
      className="group relative overflow-hidden rounded-[1.7rem] border border-[#F5C46A]/18 bg-[#080914]/78 p-2 shadow-[0_20px_90px_rgba(0,0,0,0.42),0_0_70px_rgba(124,58,237,0.18)] backdrop-blur-2xl transition duration-300 focus-within:border-[#F5C46A]/45 focus-within:shadow-[0_24px_100px_rgba(0,0,0,0.46),0_0_90px_rgba(245,196,106,0.14),0_0_120px_rgba(124,58,237,0.22)] sm:p-3"
    >
      <div className="pointer-events-none absolute inset-x-8 top-0 h-px bg-gradient-to-r from-transparent via-[#F5C46A]/70 to-transparent" />
      <div className="pointer-events-none absolute inset-0 rounded-[1.7rem] bg-gradient-to-br from-white/[0.055] via-transparent to-[#7C3AED]/[0.08]" />
      <div className="relative flex flex-col gap-2 sm:flex-row sm:items-end sm:gap-3">
        <textarea
          ref={textareaRef}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask Orion anything..."
          rows={1}
          className="max-h-44 min-h-[74px] flex-1 resize-none bg-transparent px-4 py-4 text-base leading-7 text-zinc-100 outline-none placeholder:text-zinc-500 placeholder:tracking-wide sm:min-h-[78px]"
          aria-label="Mission prompt"
        />
        <motion.button
          whileHover={{ y: -2, scale: 1.01 }}
          whileTap={{ scale: 0.98 }}
          type="submit"
          disabled={isLoading || !value.trim()}
          className="relative inline-flex h-14 shrink-0 items-center justify-center gap-2 overflow-hidden rounded-2xl bg-gradient-to-r from-[#5B21B6] via-[#7C3AED] to-[#A855F7] px-6 text-sm font-semibold text-white shadow-[0_0_42px_rgba(124,58,237,0.4)] transition disabled:cursor-not-allowed disabled:from-zinc-800 disabled:via-zinc-800 disabled:to-zinc-700 disabled:text-zinc-400 disabled:shadow-none sm:h-16 sm:px-7"
        >
          <span className="absolute inset-0 translate-x-[-120%] bg-gradient-to-r from-transparent via-white/25 to-transparent transition duration-700 group-hover:translate-x-[120%]" />
          <Rocket className="relative h-4 w-4" aria-hidden="true" />
          <span className="relative">{isLoading ? "Routing" : "Launch"}</span>
        </motion.button>
      </div>
    </motion.form>
  );
}