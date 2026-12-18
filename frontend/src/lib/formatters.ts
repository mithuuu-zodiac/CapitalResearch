const BENCHMARK_LABELS: Record<string, string> = {
  "^NSEBANK": "NIFTY Bank",
  "^NSEI": "NIFTY 50",
  "^BSESN": "BSE SENSEX",
  "^GSPC": "S&P 500",
  "BKX": "KBW Nasdaq Bank",
};

export function formatBenchmarkName(ticker: string, fallbackName?: string): string {
  const clean = ticker.trim().toUpperCase();
  if (BENCHMARK_LABELS[clean]) return BENCHMARK_LABELS[clean];
  if (fallbackName) {
    const cleanedFallback = fallbackName.replace(/\s+Index$/i, "").trim();
    if (cleanedFallback && !cleanedFallback.startsWith("^")) return cleanedFallback;
  }
  return clean.replace(/^\^+/, "") || "Benchmark";
}

export function formatSeriesLabel(label: string, benchmarkPresets?: Record<string, string>): string {
  const benchMatch = label.match(/^(\^?[A-Z0-9._-]+)\s*\(Bench(?:mark)?\)$/i);
  if (benchMatch) {
    const rawSym = benchMatch[1];
    return `${formatBenchmarkName(rawSym, benchmarkPresets?.[rawSym])} (Benchmark)`;
  }
  if (label.startsWith("^")) return formatBenchmarkName(label, benchmarkPresets?.[label]);
  return label;
}

export function formatDateRange(start?: string | null, end?: string | null): string {
  if (!start || !end) return "No window loaded";
  return `${start} to ${end}`;
}
