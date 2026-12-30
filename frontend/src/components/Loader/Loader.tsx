import { motion } from "framer-motion";

import OmLogo from "../OmLogo/OmLogo";

type LoaderProps = {
  message: string;
};

export default function Loader({ message }: LoaderProps) {
  return (
    <motion.div
      key={message}
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: 10 }}
      transition={{ duration: 0.24 }}
      className="flex max-w-full items-center gap-3 rounded-[1.4rem] border border-[#F5C46A]/16 bg-[#141024]/66 px-4 py-3 text-sm text-zinc-300 shadow-[0_18px_60px_rgba(245,196,106,0.08)] backdrop-blur-2xl"
    >
      <OmLogo state="thinking" size="xs" />
      <span className="min-w-0 break-words">{message}</span>
    </motion.div>
  );
}