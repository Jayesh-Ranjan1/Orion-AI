import { motion } from "framer-motion";

import type { ProviderState } from "../../types/mission";
import { providerLabel, providerTone } from "../../utils/provider";

type StatusBadgeProps = {
  providerState: ProviderState;
};

export default function StatusBadge({ providerState }: StatusBadgeProps) {
  const label = providerState === "offline" ? "Provider Offline" : `${providerLabel(providerState)} Connected`;

  return (
    <motion.div
      initial={{ opacity: 0, y: -8 }}
      animate={{ opacity: 1, y: 0 }}
      className={`inline-flex items-center gap-2 rounded-full border px-3 py-2 text-xs font-medium shadow-lg backdrop-blur ${providerTone(providerState)}`}
    >
      <motion.span
        animate={{ scale: [1, 1.32, 1], opacity: [0.75, 1, 0.75] }}
        transition={{ duration: 1.8, repeat: Infinity, ease: "easeInOut" }}
        className="h-2 w-2 rounded-full bg-current"
      />
      <span className="hidden sm:inline">{label}</span>
      <span className="sm:hidden">{providerLabel(providerState)}</span>
    </motion.div>
  );
}