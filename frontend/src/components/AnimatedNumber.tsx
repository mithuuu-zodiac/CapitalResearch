import { useEffect, useRef, useState } from "react";
import { useReducedMotion } from "motion/react";

interface AnimatedNumberProps {
  value: number | null | undefined;
  decimals?: number;
  prefix?: string;
  suffix?: string;
  signed?: boolean;
  localeFormat?: boolean;
}

export function AnimatedNumber({
  value,
  decimals = 2,
  prefix = "",
  suffix = "",
  signed = false,
  localeFormat = true,
}: AnimatedNumberProps) {
  const prefersReduced = useReducedMotion();
  const target = typeof value === "number" && Number.isFinite(value) ? value : null;
  const [display, setDisplay] = useState<number>(target ?? 0);
  const prevRef = useRef<number>(target ?? 0);

  useEffect(() => {
    if (target === null) return;
    if (prefersReduced) {
      setDisplay(target);
      prevRef.current = target;
      return;
    }

    const startVal = prevRef.current;
    const delta = target - startVal;
    if (Math.abs(delta) < 1e-6) {
      setDisplay(target);
      return;
    }

    const duration = 420;
    const t0 = performance.now();
    let raf = 0;

    const tick = (now: number) => {
      const p = Math.min(1, (now - t0) / duration);
      // Cubic ease-out
      const eased = 1 - Math.pow(1 - p, 3);
      setDisplay(startVal + delta * eased);
      if (p < 1) {
        raf = requestAnimationFrame(tick);
      } else {
        prevRef.current = target;
        setDisplay(target);
      }
    };

    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, prefersReduced]);

  if (target === null) return <span>N/A</span>;

  const signStr = signed && display > 0 ? "+" : "";
  const formatted = localeFormat
    ? display.toLocaleString(undefined, {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals,
      })
    : display.toFixed(decimals);

  return (
    <span className="measured-mono">
      {prefix}
      {signStr}
      {formatted}
      {suffix}
    </span>
  );
}
