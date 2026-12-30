import { motion } from "framer-motion";

export const ORION_OM_LOGO_SRC = "/assets/om/om-logo.png";
export const ORION_OM_BACKGROUND_SRC = "/assets/om/om-background.png";

type OmLogoProps = {
  state?: "idle" | "thinking" | "complete";
  size?: "xs" | "sm" | "md" | "lg" | "hero";
  className?: string;
  decorative?: boolean;
};

const sizeClass = {
  xs: "h-7 w-7",
  sm: "h-9 w-9",
  md: "h-11 w-11",
  lg: "h-16 w-16",
  hero: "h-24 w-24 sm:h-28 sm:w-28",
};

export default function OmLogo({ state = "idle", size = "md", className = "", decorative = false }: OmLogoProps) {
  const isThinking = state === "thinking";

  return (
    <motion.span
      initial={false}
      animate={isThinking ? { opacity: [0.88, 1, 0.88] } : { opacity: 1 }}
      transition={isThinking ? { duration: 2.4, repeat: Infinity, ease: "easeInOut" } : { duration: 0.2 }}
      className={`relative inline-grid shrink-0 place-items-center overflow-hidden rounded-full ${sizeClass[size]} ${className}`}
      aria-label={decorative ? undefined : "Orion Om mark"}
      aria-hidden={decorative ? "true" : undefined}
    >
      <span className="absolute inset-0 rounded-full bg-[#0A0912]" />
      <span
        className="relative h-full w-full bg-cover bg-center bg-no-repeat drop-shadow-[0_0_10px_rgba(245,196,106,0.28)]"
        style={{ backgroundImage: `url(${ORION_OM_LOGO_SRC})`, backgroundSize: "310% auto", backgroundPosition: "50% 48%" }}
      />
    </motion.span>
  );
}