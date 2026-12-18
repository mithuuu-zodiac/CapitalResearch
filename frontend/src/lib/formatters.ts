const BENCHMARK_LABELS: Record<string, string> = {
  "^NSEBANK": "NIFTY Bank",
  "^NSEI": "NIFTY 50",
  "^BSESN": "BSE SENSEX",
  "^GSPC": "S&P 500",
  "BKX": "KBW Nasdaq Bank",
};

/**
 * Converts raw Yahoo Finance benchmark symbols (including leading `^`) into clean human-readable names.
 */
export function formatBenchmarkName(ticker: string, fallbackName?: string): string {
  const clean = ticker.trim().toUpperCase();
  if (BENCHMARK_LABELS[clean]) {
    return BENCHMARK_LABELS[clean];
  }
  if (fallbackName) {
    const cleanedFallback = fallbackName.replace(/\s+Index$/i, "").trim();
    if (cleanedFallback && !cleanedFallback.startsWith("^")) {
      return cleanedFallback;
    }
  }
  return clean.replace(/^\^+/, "") || "Benchmark";
}

/**
 * Strips Yahoo caret prefixes and normalizes benchmark suffixes for charts and tables.
 */
export function formatSeriesLabel(label: string, benchmarkPresets?: Record<string, string>): string {
  const benchMatch = label.match(/^(\^?[A-Z0-9._-]+)\s*\(Bench(?:mark)?\)$/i);
  if (benchMatch) {
    const rawSym = benchMatch[1];
    const presetName = benchmarkPresets?.[rawSym];
    return `${formatBenchmarkName(rawSym, presetName)} (Benchmark)`;
  }
  if (label.startsWith("^")) {
    const presetName = benchmarkPresets?.[label];
    return formatBenchmarkName(label, presetName);
  }
  return label;
}

/**
 * Formats an ISO date span concisely for dashboard headers and captions.
 */
export function formatDateRange(start?: string | null, end?: string | null): string {
  if (!start || !end) return "No window loaded";
  return `${start} to ${end}`;
}
