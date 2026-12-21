import { useMemo, useState } from "react";
import { ChevronDown, Plus, RefreshCw, RotateCcw, SlidersHorizontal, X, Users, GraduationCap, Mail } from "lucide-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import type { Data } from "plotly.js-dist-min";
import { AnimatedNumber } from "../components/AnimatedNumber";
import { DataTable, type ColumnDef } from "../components/DataTable";
import { getConsoleThemeColors, PlotlyChart } from "../components/PlotlyChart";
import { SparklineSvg } from "../components/SparklineSvg";
import { InstitutionMark } from "../components/InstitutionMark";
import { formatBenchmarkName, formatDateRange, formatSeriesLabel } from "../lib/formatters";
import type { AppPayload, FrequencyType, QualityRow, RiskAppetite, ThemeMode } from "../types";

interface HomeViewProps {
  payload: AppPayload;
  theme: ThemeMode;
  isBusy: boolean;
  onAction: (action: string, data?: unknown) => void;
}

export function HomeView({ payload, theme, isBusy, onAction }: HomeViewProps) {
  const { config, home } = payload;
  const pal = getConsoleThemeColors(theme);
  const reduceMotion = useReducedMotion();

  const [isConfigOpen, setIsConfigOpen] = useState(false);
  const [tickers, setTickers] = useState<string[]>(config.tickers);
  const [customInput, setCustomInput] = useState("");
  const [startDate, setStartDate] = useState(config.start_date);
  const [endDate, setEndDate] = useState(config.end_date);
  const [frequency, setFrequency] = useState<FrequencyType>(config.frequency);
  const [benchmark, setBenchmark] = useState(config.benchmark_ticker);
  const [customBenchmark, setCustomBenchmark] = useState(
    config.benchmark_ticker in config.benchmark_presets ? "" : config.benchmark_ticker
  );
  const [horizon, setHorizon] = useState<1 | 5>(config.horizon_years);
  const [appetite, setAppetite] = useState<RiskAppetite>(config.risk_appetite);
  const [amount, setAmount] = useState(String(config.investment_amount));
  const [rfPct, setRfPct] = useState(String((config.risk_free_rate * 100).toFixed(2)));

  const presetKeys = Object.keys(config.preset_banks);
  const customTickers = tickers.filter((t) => !presetKeys.includes(t));
  const cleanBench = formatBenchmarkName(home.benchmark_ticker, home.benchmark_name);

  const toggleTicker = (symbol: string) => {
    setTickers((prev) => (prev.includes(symbol) ? prev.filter((t) => t !== symbol) : [...prev, symbol]));
  };

  const addCustomTickers = () => {
    const parts = customInput
      .split(",")
      .map((s) => s.trim().toUpperCase())
      .filter(Boolean);
    if (parts.length === 0) return;
    setTickers((prev) => {
      const next = [...prev];
      for (const p of parts) {
        if (!next.includes(p)) next.push(p);
      }
      return next;
    });
    setCustomInput("");
  };

  const handleFetch = (forceRefresh = false) => {
    if (tickers.length === 0) return;
    const effectiveBench = benchmark === "__custom__" ? customBenchmark.trim().toUpperCase() || "^NSEBANK" : benchmark;
    onAction(forceRefresh ? "force_refresh_data" : "fetch_data", {
      tickers,
      start_date: startDate,
      end_date: endDate,
      frequency,
      benchmark_ticker: effectiveBench,
      horizon_years: horizon,
      risk_appetite: appetite,
      investment_amount: Math.max(1000, Number(amount) || 1000000),
      risk_free_rate: Math.max(0, Math.min(0.25, (Number(rfPct) || 6.5) / 100)),
    });
    setIsConfigOpen(false);
  };

  const handleReset = () => {
    const core = ["KOTAKBANK.NS", "ICICIBANK.NS", "HDFCBANK.NS", "AXISBANK.NS"];
    setTickers(core);
    onAction("reset_banks", {});
    setIsConfigOpen(false);
  };

  const strongestAsset = useMemo(() => {
    if (!home.quality_rows || home.quality_rows.length === 0) return null;
    return [...home.quality_rows].sort(
      (a, b) => (Number(b["Total Return (%)"]) || -Infinity) - (Number(a["Total Return (%)"]) || -Infinity)
    )[0];
  }, [home.quality_rows]);

  const qualityCols: ColumnDef<QualityRow & Record<string, unknown>>[] = useMemo(
    () => [
      { key: "Ticker", label: "Symbol" },
      { key: "Company", label: "Institution", render: (r) => <span className="institution-cell"><InstitutionMark ticker={String(r.Ticker)} name={String(r.Company)} size="sm" logoToken={payload.logo_dev_publishable_key} /><span>{String(r.Company)}</span></span> },
      {
        key: "sparkline",
        label: "Price Trend",
        render: (r) => (
          <SparklineSvg
            values={(r.sparkline as number[]) || []}
            positive={(Number(r["Total Return (%)"]) || 0) >= 0}
          />
        ),
      },
      { key: "Latest Price", label: "Last Price", numeric: true, decimals: 2 },
      { key: "Total Return (%)", label: "Total Return", numeric: true, decimals: 2, suffix: "%" },
      { key: "Ann. Return (%)", label: "Ann. Return", numeric: true, decimals: 2, suffix: "%" },
      { key: "Ann. Volatility (%)", label: "Ann. Volatility", numeric: true, decimals: 2, suffix: "%" },
      { key: "Max Drawdown (%)", label: "Max Drawdown", numeric: true, decimals: 2, suffix: "%" },
      { key: "Avg Volume", label: "Avg Volume", numeric: true },
      { key: "Latest Volume", label: "Latest Volume", numeric: true },
    ],
    [payload.logo_dev_publishable_key],
  );

  const chartTraces: Data[] = useMemo(() => {
    const entries = Object.entries(home.normalized_series.series);
    let idx = 0;
    return entries.map(([rawName, vals]) => {
      const isBench = rawName.includes("(Bench)");
      const displayName = formatSeriesLabel(rawName, config.benchmark_presets);
      const color = isBench ? pal.bench : pal.series[idx++ % pal.series.length];
      return {
        type: "scatter",
        mode: "lines",
        name: displayName,
        x: home.normalized_series.dates,
        y: vals,
        line: {
          color,
          width: isBench ? 2.2 : 2,
          dash: isBench ? "dash" : "solid",
        },
      };
    });
  }, [home.normalized_series, config.benchmark_presets, pal]);

  const cardMotion = (index: number) =>
    reduceMotion
      ? {}
      : {
          initial: { opacity: 0, y: 8 },
          animate: { opacity: 1, y: 0 },
          transition: { duration: 0.22, delay: index * 0.04, ease: [0.22, 1, 0.36, 1] as const },
        };

  return (
    <div>
      <section className="editorial-hero" aria-label="Project overview">
        <div className="editorial-hero-image" aria-hidden="true" />
        <div className="editorial-hero-content">
          <div className="eyebrow"><span className="eyebrow-dot" /> MBA FINANCE PROJECT · INDIA</div>
          <h2>CapitalResearch<br /><em>Financial Analytics</em></h2>
          <p>An interactive financial research platform developed to study the performance and risk of four major Indian banks. It brings portfolio optimisation, systematic trading and financial econometrics into one workspace, turning market data into structured analysis.</p>
          <div className="hero-meta"><span>{home.valid_tickers.length} INSTITUTIONS TRACKED</span><i /> <span>{config.frequency.toUpperCase()} MARKET SERIES</span><i /> <span>{home.common_obs.toLocaleString()} OBSERVATIONS</span></div>
        </div>
        <div className="hero-watermark">CR<span>.</span></div>
      </section>
      <section className="institution-ribbon" aria-label="Institutions in the current universe">
        <span className="ribbon-label">COVERED INSTITUTIONS</span>
        <div className="ribbon-logos">{home.quality_rows.slice(0, 8).map((row) => <div className="ribbon-logo" key={row.Ticker}><InstitutionMark ticker={row.Ticker} name={row.Company} logoToken={payload.logo_dev_publishable_key} /><span>{row.Company}</span></div>)}</div>
      </section>
      <div className="page-head">
        <div className="page-head-copy">
          <h1>Market Universe and Cumulative Performance</h1>
          <span className="section-caption">
            {cleanBench} benchmark, {config.frequency} bars, {home.common_obs} observations ({formatDateRange(home.common_start, home.common_end)})
          </span>
        </div>

        <div className="page-head-actions">
          <button
            type="button"
            className="btn"
            aria-expanded={isConfigOpen}
            onClick={() => setIsConfigOpen((prev) => !prev)}
          >
            <SlidersHorizontal size={15} />
            <span>Configure Universe</span>
            <ChevronDown
              size={15}
              style={{
                transform: isConfigOpen ? "rotate(180deg)" : "rotate(0deg)",
                transition: "transform 160ms ease",
              }}
            />
          </button>

          {!isConfigOpen && (
            <button
              type="button"
              className="btn btn--primary"
              disabled={isBusy || tickers.length === 0}
              onClick={() => handleFetch(true)}
            >
              <RefreshCw size={15} />
              <span>{isBusy ? "Refreshing..." : "Force Refresh"}</span>
            </button>
          )}
        </div>
      </div>

      <AnimatePresence initial={false}>
        {isConfigOpen && (
          <motion.section
            className="drawer-panel"
            initial={reduceMotion ? false : { opacity: 0, y: -8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={reduceMotion ? undefined : { opacity: 0, y: -6 }}
            transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
          >
            <div className="field" style={{ marginBottom: "var(--space-sm)" }}>
              <span className="field-label">Preloaded Indian banking basket (click to toggle)</span>
              <div className="ticker-row">
                {presetKeys.map((sym) => {
                  const active = tickers.includes(sym);
                  const shortName = config.preset_banks[sym].replace(" Bank", "");
                  return (
                    <button
                      key={sym}
                      type="button"
                      className={`ticker-pill ${active ? "ticker-pill--active" : ""}`}
                      onClick={() => toggleTicker(sym)}
                    >
                      <span>{sym}</span>
                      <span style={{ color: active ? "var(--color-ink-2)" : "var(--color-muted)" }}>{shortName}</span>
                    </button>
                  );
                })}
                {customTickers.map((sym) => (
                  <button
                    key={sym}
                    type="button"
                    className="ticker-pill ticker-pill--active"
                    onClick={() => toggleTicker(sym)}
                    title="Remove custom ticker"
                  >
                    <span>{sym}</span>
                    <X size={12} />
                  </button>
                ))}
              </div>
            </div>

            <div className="grid-4" style={{ marginBottom: "var(--space-sm)" }}>
              <div className="field">
                <label className="field-label" htmlFor="custom-ticker-input">
                  Add Yahoo Finance symbol
                </label>
                <div style={{ display: "flex", gap: "var(--space-xs)" }}>
                  <input
                    id="custom-ticker-input"
                    className="input-control input-control--mono"
                    value={customInput}
                    placeholder="e.g. JPM, RELIANCE.NS"
                    onChange={(e) => setCustomInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        addCustomTickers();
                      }
                    }}
                  />
                  <button type="button" className="btn" onClick={addCustomTickers} aria-label="Add ticker">
                    <Plus size={15} />
                  </button>
                </div>
              </div>

              <div className="field">
                <label className="field-label" htmlFor="start-date-input">
                  Start date
                </label>
                <input
                  id="start-date-input"
                  type="date"
                  className="input-control input-control--mono"
                  value={startDate}
                  max={endDate}
                  onChange={(e) => setStartDate(e.target.value)}
                />
              </div>

              <div className="field">
                <label className="field-label" htmlFor="end-date-input">
                  End date
                </label>
                <input
                  id="end-date-input"
                  type="date"
                  className="input-control input-control--mono"
                  value={endDate}
                  min={startDate}
                  onChange={(e) => setEndDate(e.target.value)}
                />
              </div>

              <div className="field">
                <label className="field-label" htmlFor="benchmark-select">
                  Market benchmark
                </label>
                <select
                  id="benchmark-select"
                  className="select-control"
                  value={benchmark}
                  onChange={(e) => setBenchmark(e.target.value)}
                >
                  {Object.entries(config.benchmark_presets).map(([k, v]) => (
                    <option key={k} value={k}>
                      {formatBenchmarkName(k, v)}
                    </option>
                  ))}
                  <option value="__custom__">Custom symbol...</option>
                </select>
                {benchmark === "__custom__" && (
                  <input
                    className="input-control input-control--mono"
                    value={customBenchmark}
                    placeholder="SBIN.NS or GSPC"
                    onChange={(e) => setCustomBenchmark(e.target.value)}
                  />
                )}
              </div>
            </div>

            <div className="grid-4" style={{ marginBottom: "var(--space-md)" }}>
              <div className="field">
                <span className="field-label">Data frequency</span>
                <div className="segmented" role="group" aria-label="Data frequency">
                  {(["Daily", "Weekly", "Monthly"] as FrequencyType[]).map((f) => (
                    <button
                      key={f}
                      type="button"
                      className={`seg-btn ${frequency === f ? "seg-btn--active" : ""}`}
                      onClick={() => setFrequency(f)}
                    >
                      {f}
                    </button>
                  ))}
                </div>
              </div>

              <div className="field">
                <span className="field-label">Investment horizon</span>
                <div className="segmented" role="group" aria-label="Investment horizon">
                  {([1, 5] as const).map((h) => (
                    <button
                      key={h}
                      type="button"
                      className={`seg-btn ${horizon === h ? "seg-btn--active" : ""}`}
                      onClick={() => setHorizon(h)}
                    >
                      {h} Year{h > 1 ? "s" : ""}
                    </button>
                  ))}
                </div>
              </div>

              <div className="field">
                <span className="field-label">Risk appetite</span>
                <div className="segmented" role="group" aria-label="Risk appetite">
                  {(["Conservative", "Moderate", "Aggressive"] as RiskAppetite[]).map((r) => (
                    <button
                      key={r}
                      type="button"
                      className={`seg-btn ${appetite === r ? "seg-btn--active" : ""}`}
                      onClick={() => setAppetite(r)}
                    >
                      {r}
                    </button>
                  ))}
                </div>
              </div>

              <div style={{ display: "grid", gridTemplateColumns: "1fr 110px", gap: "var(--space-xs)" }}>
                <div className="field">
                  <label className="field-label" htmlFor="inv-amount">
                    Capital amount
                  </label>
                  <input
                    id="inv-amount"
                    type="number"
                    className="input-control input-control--mono"
                    value={amount}
                    onChange={(e) => setAmount(e.target.value)}
                  />
                </div>
                <div className="field">
                  <label className="field-label" htmlFor="rf-rate">
                    Rf (% p.a.)
                  </label>
                  <input
                    id="rf-rate"
                    type="number"
                    step="0.25"
                    className="input-control input-control--mono"
                    value={rfPct}
                    onChange={(e) => setRfPct(e.target.value)}
                  />
                </div>
              </div>
            </div>

            <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "var(--space-sm)" }}>
              <button
                type="button"
                className="btn btn--primary"
                disabled={isBusy || tickers.length === 0}
                onClick={() => handleFetch()}
              >
                <RefreshCw size={15} />
                <span>{isBusy ? "Fetching Market Data..." : "Apply & Fetch Data"}</span>
              </button>
              <button type="button" className="btn" disabled={isBusy} onClick={handleReset}>
                <RotateCcw size={15} />
                <span>Reset 4 Core Banks</span>
              </button>
              <span style={{ fontSize: "var(--text-xs)", color: "var(--color-muted)" }}>
                {appetite} profile: {config.appetite_profiles[appetite]?.description}
              </span>
            </div>
          </motion.section>
        )}
      </AnimatePresence>

      {home.warnings.length > 0 && (
        <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-xs)", marginBottom: "var(--space-md)" }}>
          {home.warnings.map((w, i) => (
            <div key={i} className="disagreement-box">
              <span>{w}</span>
            </div>
          ))}
        </div>
      )}

      <div className="kpi-grid">
        <motion.div className="kpi-card" {...cardMotion(0)}>
          <div className="stat-label">Active Universe</div>
          <div className="stat-value">
            {home.valid_tickers.length}/{config.tickers.length} Assets
          </div>
          <div className="stat-note stat-note--cool">
            {home.common_obs} aligned bars ({config.frequency})
          </div>
        </motion.div>

        <motion.div className="kpi-card" {...cardMotion(1)}>
          <div className="stat-label">Strongest Historical Performer</div>
          <div className="stat-value">
            {strongestAsset ? (
              <AnimatedNumber value={Number(strongestAsset["Total Return (%)"])} decimals={2} suffix="%" signed />
            ) : (
              "N/A"
            )}
          </div>
          <div
            className={`stat-note ${
              (Number(strongestAsset?.["Total Return (%)"]) || 0) >= 0 ? "stat-note--ok" : "stat-note--bad"
            }`}
          >
            {strongestAsset ? `${strongestAsset.Company} (${strongestAsset.Ticker})` : "No series loaded"}
          </div>
        </motion.div>

        <motion.div className="kpi-card" {...cardMotion(2)}>
          <div className="stat-label">{cleanBench} Return</div>
          <div className="stat-value">
            <AnimatedNumber value={home.benchmark_return_pct} decimals={2} suffix="%" signed />
          </div>
          <div className={`stat-note ${(home.benchmark_return_pct ?? 0) >= 0 ? "stat-note--ok" : "stat-note--bad"}`}>
            {formatDateRange(home.common_start, home.common_end)}
          </div>
        </motion.div>

        <motion.div className="kpi-card" {...cardMotion(3)}>
          <div className="stat-label">Data Feed &amp; Mandate</div>
          <div className="stat-value">{home.from_cache ? "Cached Feed" : "Live Feed"}</div>
          <div className="stat-note stat-note--accent">
            Updated {home.fetched_at} | {config.risk_appetite} {config.horizon_years}Y
          </div>
        </motion.div>
      </div>

      <div className="panel">
        <PlotlyChart
          data={chartTraces}
          theme={theme}
          title={`Normalized Cumulative Performance vs ${cleanBench} (${config.frequency}, Base = 100)`}
          yTitle="Indexed Value (Base = 100)"
          height={420}
        />
      </div>

      <div className="section-header">
        <h2>Asset Performance Snapshot</h2>
        <span className="section-caption">Return profile, downside risk and trading activity across the selected universe</span>
      </div>

      <DataTable
        rows={home.quality_rows as unknown as Array<QualityRow & Record<string, unknown>>}
        columns={qualityCols}
        maxHeight={420}
      />

      <div className="disclosure-box">
        Portfolio Optimisation, Algorithmic Trading, Financial Econometrics, Decision Engine, and Excel/PDF exports all run against this synchronized market dataset.
      </div>

      <section className="project-credits" aria-labelledby="project-credits-title">
        <div className="credits-heading">
          <div>
            <div className="eyebrow"><span className="eyebrow-dot" /> PROJECT CONTRIBUTORS</div>
            <h2 id="project-credits-title">Project Team &amp; Academic Credits</h2>
            <p>Developed as part of the MBA programme at NMIMS Bengaluru.</p>
          </div>
          <span className="credits-project-tag">CAPITALRESEARCH</span>
        </div>
        <div className="credits-layout">
          <div className="credits-team">
            <div className="credits-subhead"><Users size={16} /><span>Team members</span></div>
            <div className="credits-member-grid">
              {[
                ["Kajal Keshwala", "kajal.devsibhaikeshwala541@nmims.in"], ["Kapindhra Vennam", "kapindhra.vennam536@nmims.in"], ["Mithun M P", "mithun.mp087@nmims.in"],
                ["Ramya Subramanyam", "ramya.subramanyam369@nmims.in"], ["Shweta Gupta", "shweta.gupta575@nmims.in"],
                ["Smriti Anchan", "smriti.anchan217@nmims.in"],
              ].map(([name, email], index) => (
                <div className="credits-member" key={email}>
                  <span className="credits-avatar">{index + 1}</span>
                  <span className="credits-member-copy">
                    <strong>{name}</strong>
                    <a href={`mailto:${email}`}><Mail size={12} />{email}</a>
                  </span>
                </div>
              ))}
            </div>
          </div>
          <aside className="credits-academic">
            <div className="credits-subhead"><GraduationCap size={17} /><span>Academic details</span></div>
            <dl>
              <div><dt>Programme</dt><dd>MBA</dd></div>
              <div><dt>Institution</dt><dd>SVKM’s Narsee Monjee Institute of Management Studies (NMIMS)</dd></div>
              <div><dt>Campus</dt><dd>Bengaluru</dd></div>
              <div><dt>Faculty mentor</dt><dd>Dr. Neha Chhabra Roy</dd></div>
              <div><dt>Project</dt><dd>CapitalResearch - Financial Analytics Platform</dd></div>
            </dl>
          </aside>
        </div>
      </section>
    </div>
  );
}
