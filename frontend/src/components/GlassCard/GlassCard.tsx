import type { ReactNode } from "react";

type GlassCardProps = {
  children: ReactNode;
  className?: string;
  ariaLabel?: string;
};

export default function GlassCard({ children, className = "", ariaLabel }: GlassCardProps) {
  return (
    <section
      aria-label={ariaLabel}
      className={`rounded-2xl border border-white/10 bg-zinc-950/45 shadow-[0_18px_80px_rgba(0,0,0,0.34)] backdrop-blur-2xl ${className}`}
    >
      {children}
    </section>
  );
}