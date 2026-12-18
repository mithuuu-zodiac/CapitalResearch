import { motion, useReducedMotion } from "motion/react";

interface HorizontalBarProps {
  label: string;
  valuePct: number;
  maxPct?: number;
  color?: string;
  delayIndex?: number;
  rightText?: string;
}

export function HorizontalBar({
  label,
  valuePct,
  maxPct = 100,
  color = "var(--color-cool)",
  delayIndex = 0,
  rightText,
}: HorizontalBarProps) {
  const prefersReduced = useReducedMotion();
  const ratio = Math.max(0, Math.min(1, valuePct / (maxPct || 100)));

  return (
    <div className="hbar-row">
      <span style={{ fontSize: "var(--text-xs)", color: "var(--color-ink-2)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
        {label}
      </span>
      <div className="hbar-track">
        <motion.div
          className="hbar-fill"
          style={{ backgroundColor: color }}
          initial={prefersReduced ? { scaleX: ratio } : { scaleX: 0.04 }}
          animate={{ scaleX: ratio }}
          transition={{
            duration: 0.42,
            delay: prefersReduced ? 0 : delayIndex * 0.045,
            ease: [0.22, 1, 0.36, 1],
          }}
        />
      </div>
      <span className="measured-mono" style={{ fontSize: "var(--text-xs)", textAlign: "right", color: "var(--color-ink)" }}>
        {rightText ?? `${valuePct.toFixed(1)}%`}
      </span>
    </div>
  );
}
