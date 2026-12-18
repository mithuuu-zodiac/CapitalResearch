import { useMemo, useState } from "react";
import { AlertTriangle, ChevronDown, ChevronUp, RotateCcw, SlidersHorizontal } from "lucide-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import type { Data } from "plotly.js-dist-min";
import { AnimatedNumber } from "../components/AnimatedNumber";
import { DataTable, type ColumnDef } from "../components/DataTable";
import { HorizontalBar } from "../components/HorizontalBar";
import { getConsoleThemeColors, PlotlyChart } from "../components/PlotlyChart";
import type { AppPayload, DecisionStock, RiskAppetite, ThemeMode } from "../types";

interface DecisionEngineViewProps {
  payload: AppPayload;
  theme: ThemeMode;
}

const PILLAR_KEYS = [
  "risk_adjusted",
  "portfolio_div",
  "downside_garch",
  "algo_walkforward",
  "econometric_regime",
] as const;

function normalizeWeightMap(raw: Record<string, number>): Record<string, number> {
  const sum = PILLAR_KEYS.reduce((acc, k) => acc + Math.max(0, raw[k] ?? 0), 0);
  if (sum <= 1e-9) {
    return Object.fromEntries(PILLAR_KEYS.map((k) => [k, 1 / PILLAR_KEYS.length]));
  }
  return Object.fromEntries(PILLAR_KEYS.map((k) => [k, Math.max(0, raw[k] ?? 0) / sum]));
}

function statusChipClass(status: string): string {
  if (status === "Aligned") return "chip--ok";
  if (status.includes("INSUFFICIENT")) return "";
  return "chip--accent";
}

export function DecisionEngineView({ payload, theme }: DecisionEngineViewProps) {
  const { decision, config } = payload;
  const pal = getConsoleThemeColors(theme);
  const prefersReduced = useReducedMotion();

  const [showWeights, setShowWeights] = useState(false);
  const [rawWeights, setRawWeights] = useState<Record<string, number>>(
    () => decision.default_weights[config.risk_appetite] || decision.default_weights.Moderate
  );
  const [expandedTicker, setExpandedTicker] = useState<string | null>(
    decision.decisions[0]?.ticker ?? null
  );

  const normWeights = useMemo(() => normalizeWeightMap(rawWeights), [rawWeights]);

  // Live 60fps recalculation of scores, contributions, disagreement flags & alignment status from Python pillar scores
  const liveDecisions = useMemo(() => {
    if (decision.status !== "ok") return decision.decisions;
    const riskCap = decision.risk_score_caps[config.risk_appetite] ?? 65;

    const computed = decision.decisions.map((d) => {
      const contribs: Record<string, number> = {};
      let overall = 0;
      for (const k of PILLAR_KEYS) {
        const c = (d.pillar_scores[k] ?? 50) * normWeights[k];
        contribs[k] = Number(c.toFixed(2));
        overall += c;
      }
      const riskScore = d.risk_score ?? 50;

      const vals = PILLAR_KEYS.map((k) => d.pillar_scores[k] ?? 50);
      const variance = PILLAR_KEYS.reduce(
        (acc, k, idx) => acc + normWeights[k] * Math.pow(vals[idx] - overall, 2),
        0
      );
      const wStd = Math.sqrt(variance);
      const spread = Math.max(...vals) - Math.min(...vals);

      const bullish = PILLAR_KEYS.filter((k) => (d.pillar_scores[k] ?? 50) >= 65).map((k) => decision.pillar_labels[k]);
      const cautious = PILLAR_KEYS.filter((k) => (d.pillar_scores[k] ?? 50) <= 42).map((k) => decision.pillar_labels[k]);
      const disagreement = wStd >= 18 || (spread >= 40 && bullish.length > 0 && cautious.length > 0);

      let classification = "Aligned";
      if (disagreement) {
        classification = "Models Disagree";
      } else if (riskScore > riskCap) {
        classification = "Risk Cap Exceeded";
      }

      const disMsg = disagreement
        ? `Models disagree (spread ${spread.toFixed(0)} pts, weighted dispersion ${wStd.toFixed(1)}): constructive on ${
            bullish.join(", ") || "none"
          }, cautious on ${cautious.join(", ") || "none"}.`
        : "Analytical modules are broadly aligned.";

      return {
        ...d,
        overall_score: Number(overall.toFixed(1)),
        pillar_contributions: contribs,
        disagreement_flag: disagreement,
        disagreement_summary: disMsg,
        classification,
      };
    });

    computed.sort((a, b) => (b.overall_score ?? -1) - (a.overall_score ?? -1));
    return computed;
  }, [decision, config.risk_appetite, normWeights]);

  if (decision.status === "insufficient_data") {
    return (
      <div className="panel">
        <h2>INSUFFICIENT DATA</h2>
        <p style={{ marginTop: "var(--space-xs)" }}>
          Available observations fall below the minimum statistical threshold for this frequency. Extend the date window or switch to Daily frequency on Home.
        </p>
      </div>
    );
  }

  const alignedCount = liveDecisions.filter((d) => d.classification === "Aligned").length;
  const disagreeCount = liveDecisions.filter((d) => d.disagreement_flag).length;
  const topD = liveDecisions[0];
  const totalAlloc = liveDecisions.reduce((acc, d) => acc + (d.suggested_weight_pct || 0), 0);

  const summaryRows = liveDecisions.map((d) => ({
    Ticker: d.ticker,
    Company: d.company_name,
    "Overall Score": d.overall_score,
    "Risk Score": d.risk_score,
    "Model Status": d.classification,
    "Weight (%)": d.suggested_weight_pct,
    "Suggested Amount": d.suggested_amount,
    "Return Potential": d.return_potential,
    "Portfolio Role": d.portfolio_suitability,
    "Models Disagree": d.disagreement_flag ? "Yes" : "No",
  }));

  const summaryCols: ColumnDef<Record<string, unknown>>[] = [
    { key: "Ticker", label: "Ticker" },
    { key: "Company", label: "Company" },
    { key: "Overall Score", label: "Score", numeric: true, decimals: 1 },
    { key: "Risk Score", label: "Risk", numeric: true, decimals: 1 },
    {
      key: "Model Status",
      label: "Model Status",
      render: (r) => <span className={`chip ${statusChipClass(String(r["Model Status"]))}`}>{String(r["Model Status"])}</span>,
    },
    { key: "Weight (%)", label: "Alloc %", numeric: true, decimals: 1, suffix: "%" },
    { key: "Suggested Amount", label: "Capital", numeric: true, decimals: 0 },
    { key: "Return Potential", label: "Return Profile" },
    { key: "Portfolio Role", label: "Role" },
  ];

  const pillarColors: Record<string, string> = {
    risk_adjusted: pal.cool,
    portfolio_div: pal.ok,
    downside_garch: pal.accent,
    algo_walkforward: "#A78BFA",
    econometric_regime: pal.muted,
  };

  const stackTraces: Data[] = PILLAR_KEYS.map((pk) => ({
    type: "bar",
    name: decision.pillar_labels[pk],
    orientation: "h",
    y: liveDecisions.map((d) => d.ticker),
    x: liveDecisions.map((d) => d.pillar_contributions[pk] ?? 0),
    marker: { color: pillarColors[pk] },
  }));

  const riskVals = liveDecisions.map((d) => d.risk_score ?? 50);
  const scoreVals = liveDecisions.map((d) => d.overall_score ?? 50);
  const xMin = Math.max(0, Math.min(...riskVals) - 12);
  const xMax = Math.min(100, Math.max(...riskVals) + 12);
  const yMin = Math.max(0, Math.min(...scoreVals) - 6);
  const yMax = Math.min(100, Math.max(...scoreVals) + 8);

  const bubbleTraces: Data[] = liveDecisions.map((d) => ({
    type: "scatter",
    mode: "markers+text",
    name: d.ticker,
    x: [d.risk_score],
    y: [d.overall_score],
    text: [d.ticker],
    textposition: "top center",
    textfont: { size: 11, color: pal.ink },
    marker: {
      size: Math.max(13, (d.suggested_weight_pct || 10) * 0.58),
      color: d.classification === "Aligned" ? ((d.overall_score ?? 0) >= 60 ? pal.ok : pal.cool) : pal.accent,
      line: { width: 1, color: pal.ink },
    },
  }));

  const resetWeights = (appetite: RiskAppetite) => {
    setRawWeights({ ...decision.default_weights[appetite] });
  };

  return (
    <div>
      <div className="section-header" style={{ marginTop: 0 }}>
        <div>
          <h2>Dynamic Investment Decision Engine</h2>
          <span className="section-caption">
            Real-time synthesis of Portfolio Optimisation, Walk-Forward Trading, GARCH(1,1), and Econometrics ({config.horizon_years}Y / {config.risk_appetite})
          </span>
        </div>
        <button type="button" className="btn" onClick={() => setShowWeights((s) => !s)}>
          <SlidersHorizontal size={15} />
          <span>{showWeights ? "Hide Pillar Weights" : "Configure Scoring Weights"}</span>
        </button>
      </div>

      <AnimatePresence initial={false}>
        {showWeights && (
          <motion.section
            className="panel"
            initial={prefersReduced ? false : { opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.2 }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "var(--space-sm)" }}>
              <span style={{ fontSize: "var(--text-sm)", fontWeight: 500 }}>
                Transparent Pillar Weights (live auto-normalised to 100%)
              </span>
              <button type="button" className="btn" onClick={() => resetWeights(config.risk_appetite)}>
                <RotateCcw size={14} />
                <span>Reset {config.risk_appetite} Defaults</span>
              </button>
            </div>
            <div className="grid-5" style={{ marginBottom: "var(--space-sm)" }}>
              {PILLAR_KEYS.map((k) => (
                <div key={k} className="field">
                  <label className="field-label">
                    {decision.pillar_labels[k]}:{" "}
                    <span className="measured-mono" style={{ color: "var(--color-accent)" }}>
                      {(normWeights[k] * 100).toFixed(1)}%
                    </span>
                  </label>
                  <input
                    type="range"
                    min={0}
                    max={100}
                    value={Math.round((rawWeights[k] ?? 0.2) * 100)}
                    onChange={(e) =>
                      setRawWeights((prev) => ({
                        ...prev,
                        [k]: Number(e.target.value) / 100,
                      }))
                    }
                    className="range-slider"
                  />
                </div>
              ))}
            </div>
            <div className="disclosure-box" style={{ marginTop: 0 }}>
              Scoring Rules: Composite Score (0-100) is the weighted sum of all 5 analytical pillars. Model Status reports &quot;Aligned&quot;, &quot;Models Disagree&quot; when lenses diverge, or &quot;Risk Cap Exceeded&quot; when Risk Score exceeds {decision.risk_score_caps[config.risk_appetite]}. Quantitative research indicators only.
            </div>
          </motion.section>
        )}
      </AnimatePresence>

      <div className="stat-grid">
        <div className="stat-cell">
          <div className="stat-label">Highest model score</div>
          <div className="stat-value">
            {topD ? (
              <>
                {topD.ticker} (<AnimatedNumber value={topD.overall_score} decimals={1} />)
              </>
            ) : (
              "N/A"
            )}
          </div>
          <div className={`stat-note ${topD?.classification === "Aligned" ? "stat-note--ok" : "stat-note--accent"}`}>
            Risk {topD?.risk_score?.toFixed(1)} | {topD?.classification}
          </div>
        </div>
        <div className="stat-cell">
          <div className="stat-label">Aligned assets</div>
          <div className="stat-value">
            {alignedCount} / {liveDecisions.length}
          </div>
          <div className="stat-note stat-note--cool">Within {config.risk_appetite} risk cap &amp; aligned</div>
        </div>
        <div className="stat-cell">
          <div className="stat-label">Model disagreements</div>
          <div className="stat-value">{disagreeCount}</div>
          <div className={`stat-note ${disagreeCount > 0 ? "stat-note--accent" : "stat-note--ok"}`}>
            Surfaced explicitly when lenses diverge
          </div>
        </div>
        <div className="stat-cell">
          <div className="stat-label">Suggested allocation sum</div>
          <div className="stat-value">
            <AnimatedNumber value={totalAlloc} decimals={1} suffix="%" />
          </div>
          <div className="stat-note stat-note--cool">Capital: {config.investment_amount.toLocaleString()}</div>
        </div>
      </div>

      <DataTable rows={summaryRows} columns={summaryCols} />

      <div className="grid-2">
        <div className="panel">
          <PlotlyChart
            data={stackTraces}
            theme={theme}
            title="Weighted Pillar Contributions"
            xTitle="Score Points (0-100)"
            height={380}
            layout={{
              barmode: "stack",
              hovermode: "y unified",
              xaxis: { range: [0, 100] },
              yaxis: { autorange: "reversed" },
              margin: { l: 96, r: 22, t: 46, b: 112 },
            }}
          />
        </div>
        <div className="panel">
          <PlotlyChart
            data={bubbleTraces}
            theme={theme}
            title="Composite Score vs Risk Score (size = allocation)"
            xTitle="Risk Score (0 Safest to 100 Riskiest)"
            yTitle="Overall Score (0-100)"
            showLegend={false}
            height={360}
            layout={{
              hovermode: "closest",
              xaxis: { range: [xMin, xMax] },
              yaxis: { range: [yMin, yMax] },
            }}
          />
        </div>
      </div>

      <div className="section-header">
        <h2>Per-asset institutional evidence dossiers</h2>
        <span className="section-caption">Click any asset to inspect drivers, invalidation risks, and risk-appetite sensitivity</span>
      </div>

      {liveDecisions.map((d: DecisionStock) => {
        const isOpen = expandedTicker === d.ticker;
        return (
          <div key={d.ticker} className="dossier-item">
            <button
              type="button"
              className="dossier-trigger"
              aria-expanded={isOpen}
              onClick={() => setExpandedTicker(isOpen ? null : d.ticker)}
            >
              <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "var(--space-sm)" }}>
                <span className="measured-mono" style={{ color: "var(--color-ink)", fontWeight: 500 }}>
                  {d.ticker}
                </span>
                <span style={{ color: "var(--color-muted)" }}>{d.company_name}</span>
                <span className={`chip ${statusChipClass(d.classification)}`}>{d.classification}</span>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: "var(--space-md)" }}>
                <span className="chip chip--mono">Score {d.overall_score?.toFixed(1)}</span>
                <span className="chip chip--mono">Risk {d.risk_score?.toFixed(1)}</span>
                <span className="chip chip--cool chip--mono">Weight {d.suggested_weight_pct.toFixed(1)}%</span>
                {isOpen ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
              </div>
            </button>

            <AnimatePresence initial={false}>
              {isOpen && (
                <motion.div
                  className="dossier-body"
                  initial={prefersReduced ? false : { opacity: 0, y: -4 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -4 }}
                  transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
                >
                  <div style={{ display: "flex", flexWrap: "wrap", gap: "var(--space-xs)", marginBottom: "var(--space-sm)" }}>
                    <span className={`chip ${statusChipClass(d.classification)}`}>{d.classification}</span>
                    <span className="chip chip--cool">Return: {d.return_potential}</span>
                    <span className="chip">Role: {d.portfolio_suitability}</span>
                    <span className="chip">Horizon: {d.horizon_suitability}</span>
                  </div>

                  {d.disagreement_flag && (
                    <div className="disagreement-box">
                      <AlertTriangle size={15} style={{ flexShrink: 0, marginTop: 2 }} />
                      <span>
                        <strong>Model Disagreement:</strong> {d.disagreement_summary}
                      </span>
                    </div>
                  )}

                  <div className="grid-2" style={{ marginBottom: 0 }}>
                    <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-sm)" }}>
                      <div>
                        <h3 style={{ marginBottom: "var(--space-2xs)" }}>1. What the models found</h3>
                        <ul style={{ margin: 0, paddingLeft: "1.1rem", color: "var(--color-ink-2)", fontSize: "var(--text-sm)" }}>
                          {d.what_models_found.map((item, i) => (
                            <li key={i} style={{ marginBottom: "0.25rem" }}>
                              {item}
                            </li>
                          ))}
                        </ul>
                      </div>

                      <div>
                        <h3 style={{ marginBottom: "var(--space-2xs)" }}>2. Pillar scores and weighted contributions</h3>
                        {PILLAR_KEYS.map((pk, idx) => (
                          <HorizontalBar
                            key={pk}
                            label={decision.pillar_labels[pk]}
                            valuePct={d.pillar_scores[pk] ?? 0}
                            color={pillarColors[pk]}
                            delayIndex={idx}
                            rightText={`${(d.pillar_scores[pk] ?? 0).toFixed(1)} (${(d.pillar_contributions[pk] ?? 0).toFixed(1)} pts)`}
                          />
                        ))}
                      </div>

                      <div>
                        <h3 style={{ marginBottom: "var(--space-2xs)" }}>3. Why the stock received this score</h3>
                        <p style={{ fontSize: "var(--text-sm)" }}>{d.score_explanation}</p>
                      </div>

                      <div>
                        <h3 style={{ marginBottom: "var(--space-2xs)" }}>4. Risks that could invalidate this assessment</h3>
                        <ul style={{ margin: 0, paddingLeft: "1.1rem", color: "var(--color-ink-2)", fontSize: "var(--text-sm)" }}>
                          {d.invalidation_risks.map((rsk, i) => (
                            <li key={i} style={{ marginBottom: "0.25rem" }}>
                              {rsk}
                            </li>
                          ))}
                        </ul>
                      </div>
                    </div>

                    <div>
                      <h3 style={{ marginBottom: "var(--space-xs)" }}>5. Sensitivity across risk appetites</h3>
                      <DataTable rows={d.appetite_sensitivity} />
                    </div>
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        );
      })}

      <div className="disclosure-box">
        Analytical Disclosure: Scores, risk profiles, and model alignment flags reflect historical backtested performance, sample covariance, GARCH(1,1) volatility, and econometric regressions. Past performance is not a guarantee of future returns.
      </div>
    </div>
  );
}
