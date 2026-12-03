"use client";

import { motion } from "framer-motion";

interface InfinityThreadProps {
  className?: string;
  size?: "sm" | "md" | "lg";
  animated?: boolean;
}

export function InfinityThread({
  className = "",
  size = "md",
  animated = true,
}: InfinityThreadProps) {
  const dims =
    size === "sm"
      ? "w-12 h-6"
      : size === "lg"
        ? "w-44 h-22"
        : "w-24 h-12";

  return (
    <svg
      viewBox="0 0 200 100"
      fill="none"
      className={`${dims} ${className}`}
      aria-label="Klongchu SaiYai Golden Infinity Thread"
    >
      <defs>
        <linearGradient id="goldThreadA" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="#9D621E" />
          <stop offset="50%" stopColor="#D79A4A" />
          <stop offset="100%" stopColor="#C78637" />
        </linearGradient>
        <linearGradient id="goldThreadB" x1="100%" y1="0%" x2="0%" y2="100%">
          <stop offset="0%" stopColor="#E6B97A" />
          <stop offset="55%" stopColor="#C78637" />
          <stop offset="100%" stopColor="#8C5417" />
        </linearGradient>
      </defs>

      <motion.path
        d="M52 50 C52 24, 90 24, 100 50 C110 76, 148 76, 148 50 C148 24, 110 24, 100 50 C90 76, 52 76, 52 50 Z"
        stroke="url(#goldThreadA)"
        strokeWidth="5.5"
        strokeLinecap="round"
        initial={animated ? { pathLength: 0.2, opacity: 0.5 } : undefined}
        animate={
          animated
            ? {
                pathLength: [0.35, 1, 0.35],
                opacity: [0.7, 1, 0.7],
              }
            : undefined
        }
        transition={{ duration: 3.4, repeat: Infinity, ease: "easeInOut" }}
      />

      <motion.path
        d="M52 50 C52 76, 90 76, 100 50 C110 24, 148 24, 148 50 C148 76, 110 76, 100 50 C90 24, 52 24, 52 50 Z"
        stroke="url(#goldThreadB)"
        strokeWidth="2.5"
        strokeLinecap="round"
        strokeDasharray="6 6"
        animate={animated ? { strokeDashoffset: [0, -48] } : undefined}
        transition={{ duration: 4, repeat: Infinity, ease: "linear" }}
      />
    </svg>
  );
}
