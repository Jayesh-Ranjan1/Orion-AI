import { motion } from "framer-motion";
import { BrainCircuit, Database, Network, Orbit, Sparkles } from "lucide-react";

import GlassCard from "../../components/GlassCard/GlassCard";

const cards = [
  { title: "Mission", body: "Orion is an AI operating system that routes each request through the cheapest capable layer before using a provider.", icon: Orbit },
  { title: "Architecture", body: "FastAPI, Decision Engine, Provider Factory, cache, local calculator, and local knowledge modules stay cleanly separated.", icon: Network },
  { title: "Technology", body: "React, TypeScript, Vite, Tailwind CSS, Framer Motion, FastAPI, Python, and provider-agnostic LLM adapters.", icon: BrainCircuit },
  { title: "Roadmap", body: "Memory, knowledge base, search, document tools, provider scoring, and local runtime support are prepared as future modules.", icon: Sparkles },
];

export default function AboutOrionPage() {
  return (
    <div className="mx-auto w-full max-w-6xl space-y-6">
      <motion.div initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }}>
        <p className="text-[0.68rem] uppercase tracking-[0.28em] text-zinc-500">About Orion</p>
        <h2 className="mt-2 text-4xl font-semibold tracking-tight text-zinc-50">AI Operating System for Local-First Intelligence</h2>
        <p className="mt-4 max-w-3xl text-sm leading-7 text-zinc-400">
          Orion is designed to minimize unnecessary API calls while giving every response a transparent Mission Report.
        </p>
      </motion.div>

      <div className="grid gap-4 md:grid-cols-2">
        {cards.map((card, index) => {
          const Icon = card.icon;
          return (
            <motion.div key={card.title} initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: index * 0.05 }}>
              <GlassCard className="h-full p-5">
                <Icon className="h-5 w-5 text-orion-purple" aria-hidden="true" />
                <h3 className="mt-5 text-xl font-semibold text-zinc-50">{card.title}</h3>
                <p className="mt-3 text-sm leading-7 text-zinc-400">{card.body}</p>
              </GlassCard>
            </motion.div>
          );
        })}
      </div>

      <GlassCard className="p-5">
        <Database className="h-5 w-5 text-orion-purple" aria-hidden="true" />
        <h3 className="mt-4 text-lg font-semibold text-zinc-50">Version</h3>
        <p className="mt-2 text-sm text-zinc-400">Frontend v1.0.0 - Backend compatible APIs.</p>
      </GlassCard>
    </div>
  );
}
