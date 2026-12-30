import { motion } from "framer-motion";
import { memo, useMemo } from "react";

import { ORION_OM_BACKGROUND_SRC } from "../OmLogo/OmLogo";

function buildStars() {
  return Array.from({ length: 84 }, (_, index) => ({
    id: index,
    left: `${(index * 37 + 11) % 100}%`,
    top: `${(index * 53 + 7) % 100}%`,
    size: index % 19 === 0 ? 2 : index % 7 === 0 ? 1.35 : 1,
    opacity: 0.07 + ((index * 7) % 16) / 100,
    delay: (index % 12) * 0.34,
  }));
}

function buildParticles() {
  return Array.from({ length: 12 }, (_, index) => ({
    id: index,
    left: `${8 + ((index * 19) % 84)}%`,
    top: `${10 + ((index * 23) % 76)}%`,
    delay: index * 0.58,
    duration: 16 + (index % 5) * 2,
  }));
}

function SpaceBackground() {
  const stars = useMemo(buildStars, []);
  const particles = useMemo(buildParticles, []);

  return (
    <div className="pointer-events-none fixed inset-0 overflow-hidden bg-[#050611]" aria-hidden="true">
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_50%_-12%,rgba(245,196,106,0.07),transparent_25%),radial-gradient(circle_at_18%_24%,rgba(124,58,237,0.18),transparent_31%),radial-gradient(circle_at_82%_18%,rgba(37,99,235,0.1),transparent_27%),radial-gradient(circle_at_62%_84%,rgba(88,28,135,0.12),transparent_30%),linear-gradient(145deg,#02030A_0%,#080914_48%,#10101E_100%)]" />

      <div className="absolute left-1/2 top-[52%] h-[min(78vw,43rem)] w-[min(92vw,52rem)] -translate-x-1/2 -translate-y-1/2 opacity-[0.18] mix-blend-screen [mask-image:radial-gradient(ellipse_at_center,black_34%,rgba(0,0,0,0.78)_58%,transparent_84%)]">
        <img
          src={ORION_OM_BACKGROUND_SRC}
          alt=""
          draggable={false}
          className="h-full w-full select-none object-contain blur-[1.5px] saturate-125 drop-shadow-[0_0_85px_rgba(245,196,106,0.18)]"
        />
      </div>

      <div className="absolute inset-0 orion-grid opacity-[0.075]" />
      <motion.div
        animate={{ x: [0, 16, -8, 0], y: [0, -10, 8, 0], opacity: [0.13, 0.2, 0.13] }}
        transition={{ duration: 28, repeat: Infinity, ease: "easeInOut" }}
        className="absolute left-[16%] top-[7%] h-[33rem] w-[33rem] rounded-full bg-[#6D28D9]/16 blur-3xl"
      />
      <motion.div
        animate={{ x: [0, -12, 7, 0], y: [0, 9, -7, 0], opacity: [0.07, 0.13, 0.07] }}
        transition={{ duration: 34, repeat: Infinity, ease: "easeInOut" }}
        className="absolute bottom-[4%] right-[7%] h-[28rem] w-[28rem] rounded-full bg-[#F5C46A]/8 blur-3xl"
      />
      {stars.map((star) => (
        <motion.span
          key={star.id}
          animate={{ opacity: [star.opacity, star.opacity + 0.13, star.opacity] }}
          transition={{ duration: 6.4, delay: star.delay, repeat: Infinity, ease: "easeInOut" }}
          className="absolute rounded-full bg-white"
          style={{ left: star.left, top: star.top, width: star.size, height: star.size }}
        />
      ))}
      {particles.map((particle) => (
        <motion.span
          key={particle.id}
          animate={{ y: [0, -16, 0], x: [0, 6, 0], opacity: [0.035, 0.12, 0.035] }}
          transition={{ duration: particle.duration, delay: particle.delay, repeat: Infinity, ease: "easeInOut" }}
          className="absolute h-1.5 w-1.5 rounded-full bg-[#F5C46A]/22 blur-[0.2px]"
          style={{ left: particle.left, top: particle.top }}
        />
      ))}
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_center,transparent_0%,rgba(3,4,10,0.14)_60%,rgba(3,4,10,0.68)_100%)]" />
    </div>
  );
}

export default memo(SpaceBackground);