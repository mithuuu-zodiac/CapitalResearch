import { useMemo, useState } from "react";
import type { Data } from "plotly.js-dist-min";
import { AnimatedNumber } from "../components/AnimatedNumber";
import { DataTable } from "../components/DataTable";
import { HorizontalBar } from "../components/HorizontalBar";
import { getConsoleThemeColors, PlotlyChart } from "../components/PlotlyChart";
import { SubTabs } from "../components/SubTabs";
import type { AppPayload, ThemeMode } from "../types";

interface PortfolioViewProps {
  payload: AppPayload;
  theme: ThemeMode;
  isBusy: boolean;
  onAction: (action: string, data?: unknown) => void;
}

type PortTab = "Exploratory" | "Optimisation & Frontier" | "Advanced Risk" | "Goal & Markov Regimes";

export function PortfolioView({ payload, theme, isBusy, onAction }: PortfolioViewProps) {
  const { portfolio, config } = payload;
  const pal = getConsoleThemeColors(theme);
  const [subTab, setSubTab] = useState<PortTab>("Exploratory");

  const [maxWeight, setMaxWeight] = useState(portfolio.params?.max_weight_pct ?? 45);
  const [targetVol, setTargetVol] = useState(portfolio.params?.target_vol_pct ?? 24);
  const [riskPort, setRiskPort] = useState(portfolio.preferred_name || "Maximum Sharpe Ratio");

  const [gpRet, setGpRet] = useState(portfolio.params?.gp_target_ret_pct ?? 16);
  const [gpVol, setGpVol] = useState(portfolio.params?.gp_max_vol_pct ?? 22);
  const [gpW, setGpW] = useState(portfolio.params?.gp_max_weight_pct ?? 40);
  const [gpCvar, setGpCvar] = useState(portfolio.params?.gp_max_cvar_pct ?? 3.5);
  const [regimeSeries, setRegimeSeries] = useState("Portfolio");

  const applyPortParams = (extra?: Record<string, unknown>) => {
    onAction("update_portfolio_params", {
      max_weight_pct: maxWeight,
      target_vol_pct: targetVol,
      gp_target_ret_pct: gpRet,
      gp_max_vol_pct: gpVol,
      gp_max_weight_pct: gpW,
      gp_max_cvar_pct: gpCvar,
      regime_target: regimeSeries,
      ...extra,
    });
  };

  if (portfolio.status !== "ok") {
    return (
      <div className="panel">
        <h2>Portfolio Analytics requires at least 2 valid assets</h2>
        <p style={{ marginTop: "var(--space-xs)" }}>{portfolio.reason || "Add or fetch at least 2 valid tickers on Home."}</p>
      </div>
    );
  }

  const corrTrace: Data[] = useMemo(
    () => [
      {
        type: "heatmap",
        z: portfolio.correlation.matrix,
        x: portfolio.correlation.labels,
        y: portfolio.correlation.labels,
        colorscale: "RdBu",
        zmin: -1,
        zmax: 1,
        text: portfolio.correlation.matrix.map((row) => row.map((v) => v.toFixed(2))) as unknown as string[],
        texttemplate: "%{text}",
        textfont: { family: "IBM Plex Mono, Plus Jakarta Sans, monospace", size: 11 },
      },
    ],
    [portfolio.correlation]
  );

  const ddTraces: Data[] = useMemo(
    () =>
      Object.entries(portfolio.drawdowns.series).map(([k, v], i) => ({
        type: "scatter",
        mode: "lines",
        name: k,
        x: portfolio.drawdowns.dates,
        y: v,
        line: { color: pal.series[i % pal.series.length], width: 1.7 },
      })),
    [portfolio.drawdowns, pal]
  );

  const rollVolTraces: Data[] = useMemo(
    () =>
      Object.entries(portfolio.rolling_vol.series).map(([k, v], i) => ({
        type: "scatter",
        mode: "lines",
        name: k,
        x: portfolio.rolling_vol.dates,
        y: v,
        line: { color: pal.series[i % pal.series.length], width: 1.7 },
      })),
    [portfolio.rolling_vol, pal]
  );

  const frontierTraces: Data[] = useMemo(() => {
    const traces: Data[] = [];
    if (portfolio.monte_carlo.vol.length > 0) {
      traces.push({
        type: "scatter",
        mode: "markers",
        name: "Random Portfolios",
        x: portfolio.monte_carlo.vol,
        y: portfolio.monte_carlo.ret,
        marker: {
          size: 4,
          color: portfolio.monte_carlo.sharpe,
          colorscale: "Viridis",
          opacity: 0.42,
        },
      });
    }
    if (portfolio.efficient_frontier.length > 0) {
      traces.push({
        type: "scatter",
        mode: "lines",
        name: "Efficient Frontier",
        x: portfolio.efficient_frontier.map((p) => p["Volatility (%)"]),
        y: portfolio.efficient_frontier.map((p) => p["Return (%)"]),
        line: { color: pal.cool, width: 2.3 },
      });
    }
    const symbols = ["diamond", "star", "square", "circle", "triangle-up"];
    portfolio.port_markers.forEach((m, i) => {
      traces.push({
        type: "scatter",
        mode: "markers",
        name: m.name,
        x: [m.vol],
        y: [m.ret],
        hovertemplate: `${m.name}<br>Vol: %{x:.2f}%<br>Ret: %{y:.2f}%<extra></extra>`,
        marker: {
          size: 12,
          symbol: symbols[i % symbols.length],
          color: pal.series[i % pal.series.length],
          line: { width: 1.2, color: pal.ink },
        },
      });
    });
    return traces;
  }, [portfolio, pal]);

  const activeRiskReport = portfolio.risk_reports[riskPort] || Object.values(portfolio.risk_reports)[0];
  const riskSummary = activeRiskReport?.summary || {};
  const riskContribs = activeRiskReport?.contributions || [];

  const rcTraces: Data[] = useMemo(
    () => [
      {
        type: "bar",
        name: "Capital Weight (%)",
        x: riskContribs.map((r) => String(r.Asset)),
        y: riskContribs.map((r) => Number(r["Weight (%)"])),
        marker: { color: pal.cool },
      },
      {
        type: "bar",
        name: "Risk Contribution (%)",
        x: riskContribs.map((r) => String(r.Asset)),
        y: riskContribs.map((r) => Number(r["Risk Share (%)"])),
        marker: { color: pal.accent },
      },
    ],
    [riskContribs, pal]
  );

  const mk = portfolio.markov;

  return (
    <div>
      <section className="panel" style={{ display: "flex", flexWrap: "wrap", alignItems: "flex-end", gap: "var(--space-md)" }}>
        <div className="field" style={{ width: 200 }}>
          <label className="field-label" htmlFor="max-w-slider">
            Max single-asset weight: <span className="measured-mono">{maxWeight}%</span>
          </label>
          <input
            id="max-w-slider"
            type="range"
            min={25}
            max={100}
            step={5}
            value={maxWeight}
            onChange={(e) => setMaxWeight(Number(e.target.value))}
            className="range-slider"
          />
        </div>
        <div className="field" style={{ width: 200 }}>
          <label className="field-label" htmlFor="max-v-slider">
            Max volatility cap: <span className="measured-mono">{targetVol}% p.a.</span>
          </label>
          <input
            id="max-v-slider"
            type="range"
            min={12}
            max={50}
            step={1}
            value={targetVol}
            onChange={(e) => setTargetVol(Number(e.target.value))}
            className="range-slider"
          />
        </div>
        <button type="button" className="btn btn--primary" disabled={isBusy} onClick={() => applyPortParams()}>
          {isBusy ? "Solving..." : "Re-solve Portfolios"}
        </button>
        <span style={{ fontSize: "var(--text-xs)", color: "var(--color-muted)" }}>
          Profile: {config.risk_appetite} | {config.periods_per_year} periods/yr | Rf {(config.risk_free_rate * 100).toFixed(2)}%
        </span>
      </section>

      <SubTabs
        items={["Exploratory", "Optimisation & Frontier", "Advanced Risk", "Goal & Markov Regimes"]}
        active={subTab}
        onChange={setSubTab}
        layoutId="port-subtab"
      />

      {subTab === "Exploratory" && (
        <div>
          <DataTable rows={portfolio.exploratory} />
          <div className="grid-2">
            <div className="panel">
              <PlotlyChart
                data={corrTrace}
                theme={theme}
                title="Asset Return Correlation Matrix"
                showLegend={false}
                height={350}
                layout={{ hovermode: "closest", yaxis: { autorange: "reversed" } }}
              />
            </div>
            <div>
              <div className="section-header" style={{ marginTop: 0 }}>
                <h3>Annualised Covariance Matrix</h3>
              </div>
              <DataTable rows={portfolio.covariance} />
            </div>
          </div>
          <div className="grid-2">
            <div className="panel">
              <PlotlyChart data={ddTraces} theme={theme} title="Historical Drawdowns (%)" yTitle="Drawdown (%)" height={340} />
            </div>
            <div className="panel">
              <PlotlyChart
                data={rollVolTraces}
                theme={theme}
                title={`Rolling ${portfolio.rolling_window}-Bar Annualised Volatility (%)`}
                yTitle="Vol (%)"
                height={340}
              />
            </div>
          </div>
        </div>
      )}

      {subTab === "Optimisation & Frontier" && (
        <div>
          <div className="disclosure-box" style={{ marginTop: 0, marginBottom: "var(--space-md)" }}>
            <strong>Recommended for {config.risk_appetite}: {portfolio.preferred_name}</strong> — {portfolio.rationale}
          </div>
          <DataTable rows={portfolio.comparison} />
          <div className="grid-2">
            <div className="panel">
              <PlotlyChart
                data={frontierTraces}
                theme={theme}
                title="Efficient Frontier & Portfolio Strategies"
                xTitle="Annualised Volatility (%)"
                yTitle="Annualised Return (%)"
                height={430}
                layout={{ hovermode: "closest" }}
              />
            </div>
            <div className="panel">
              <div className="section-header" style={{ marginTop: 0 }}>
                <h3>Portfolio Weight Breakdown</h3>
                <span className="section-caption">Capital: {config.investment_amount.toLocaleString()}</span>
              </div>
              {Object.entries(portfolio.weights_by_port).map(([pname, wMap]) => (
                <div key={pname} style={{ marginBottom: "var(--space-md)" }}>
                  <div style={{ fontSize: "var(--text-xs)", fontWeight: 500, color: pname === portfolio.preferred_name ? "var(--color-accent)" : "var(--color-ink)", marginBottom: "var(--space-2xs)" }}>
                    {pname}
                  </div>
                  {Object.entries(wMap).map(([asset, pct], idx) => (
                    <HorizontalBar
                      key={`${pname}-${asset}`}
                      label={asset}
                      valuePct={pct}
                      color={pal.series[idx % pal.series.length]}
                      delayIndex={idx}
                      rightText={`${pct.toFixed(1)}%`}
                    />
                  ))}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {subTab === "Advanced Risk" && (
        <div>
          <div className="panel" style={{ display: "flex", alignItems: "center", gap: "var(--space-md)" }}>
            <label className="field-label" htmlFor="risk-port-sel">
              Inspect portfolio risk decomposition:
            </label>
            <select
              id="risk-port-sel"
              className="select-control"
              style={{ maxWidth: 280 }}
              value={riskPort}
              onChange={(e) => setRiskPort(e.target.value)}
            >
              {Object.keys(portfolio.risk_reports).map((k) => (
                <option key={k} value={k}>
                  {k}
                </option>
              ))}
            </select>
          </div>

          <div className="stat-grid">
            <div className="stat-cell">
              <div className="stat-label">Hist. VaR (95%)</div>
              <div className="stat-value">
                <AnimatedNumber value={riskSummary["Hist VaR 95% (%)"]} decimals={2} suffix="%" />
              </div>
              <div className="stat-note stat-note--bad">Parametric: {riskSummary["Parametric VaR 95% (%)"]?.toFixed(2)}%</div>
            </div>
            <div className="stat-cell">
              <div className="stat-label">Hist. CVaR (95%)</div>
              <div className="stat-value">
                <AnimatedNumber value={riskSummary["Hist CVaR 95% (%)"]} decimals={2} suffix="%" />
              </div>
              <div className="stat-note stat-note--bad">99% CVaR: {riskSummary["Hist CVaR 99% (%)"]?.toFixed(2)}%</div>
            </div>
            <div className="stat-cell">
              <div className="stat-label">Diversification ratio</div>
              <div className="stat-value">
                <AnimatedNumber value={riskSummary["Diversification Ratio"]} decimals={2} suffix="x" />
              </div>
              <div className="stat-note stat-note--ok">Vol reduction: {riskSummary["Diversification Vol Reduction (%)"]?.toFixed(1)}%</div>
            </div>
            <div className="stat-cell">
              <div className="stat-label">Concentration (HHI)</div>
              <div className="stat-value">
                <AnimatedNumber value={riskSummary["HHI Concentration"]} decimals={3} />
              </div>
              <div className="stat-note stat-note--cool">Effective N: {riskSummary["Effective N Assets"]?.toFixed(2)}</div>
            </div>
          </div>

          <div className="grid-2">
            <DataTable rows={riskContribs} />
            <div className="panel">
              <PlotlyChart
                data={rcTraces}
                theme={theme}
                title="Capital Weight vs Euler Risk Contribution (%)"
                yTitle="Share (%)"
                height={360}
                layout={{ barmode: "group" }}
              />
            </div>
          </div>
        </div>
      )}

      {subTab === "Goal & Markov Regimes" && (
        <div>
          <div className="section-header" style={{ marginTop: 0 }}>
            <h3>Prescriptive Goal Programming</h3>
            <span className="section-caption">
              Achieved Sharpe: {portfolio.goal_programming.sharpe} | Return: {portfolio.goal_programming.ann_return_pct}% | Vol:{" "}
              {portfolio.goal_programming.ann_vol_pct}%
            </span>
          </div>

          <div className="panel grid-5" style={{ alignItems: "end" }}>
            <div className="field">
              <label className="field-label">Target Return (% p.a.)</label>
              <input type="number" className="input-control input-control--mono" value={gpRet} onChange={(e) => setGpRet(Number(e.target.value))} />
            </div>
            <div className="field">
              <label className="field-label">Max Vol (% p.a.)</label>
              <input type="number" className="input-control input-control--mono" value={gpVol} onChange={(e) => setGpVol(Number(e.target.value))} />
            </div>
            <div className="field">
              <label className="field-label">Max Single Weight (%)</label>
              <input type="number" className="input-control input-control--mono" value={gpW} onChange={(e) => setGpW(Number(e.target.value))} />
            </div>
            <div className="field">
              <label className="field-label">Max CVaR Loss (%)</label>
              <input type="number" step="0.25" className="input-control input-control--mono" value={gpCvar} onChange={(e) => setGpCvar(Number(e.target.value))} />
            </div>
            <button type="button" className="btn btn--primary" disabled={isBusy} onClick={() => applyPortParams()}>
              Run Goal Solver
            </button>
          </div>

          <div className="grid-2">
            <DataTable rows={portfolio.goal_programming.audit} />
            <DataTable rows={portfolio.goal_programming.weights} />
          </div>

          <div className="section-header">
            <h3>Markov Chain Volatility Regime Analysis</h3>
            <div style={{ display: "flex", alignItems: "center", gap: "var(--space-xs)" }}>
              <select
                className="select-control"
                style={{ width: 200 }}
                value={regimeSeries}
                onChange={(e) => {
                  setRegimeSeries(e.target.value);
                  applyPortParams({ regime_target: e.target.value });
                }}
              >
                <option value="Portfolio">Portfolio (Max Sharpe)</option>
                {config.tickers.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {mk.status === "ok" && mk.transition_matrix ? (
            <div>
              <div className="stat-grid">
                <div className="stat-cell">
                  <div className="stat-label">Current regime</div>
                  <div className="stat-value" style={{ fontSize: "var(--text-lg)" }}>
                    {mk.current_regime}
                  </div>
                  <div className="stat-note stat-note--accent">Latest causal volatility state</div>
                </div>
                {Object.entries(mk.next_step_probs).map(([lbl, prob]) => (
                  <div key={lbl} className="stat-cell">
                    <div className="stat-label">Next-bar {lbl}</div>
                    <div className="stat-value">
                      <AnimatedNumber value={prob * 100} decimals={1} suffix="%" />
                    </div>
                    <div className="stat-note stat-note--cool">One-step Markov transition</div>
                  </div>
                ))}
              </div>
              <div className="grid-2">
                <div className="panel">
                  <PlotlyChart
                    data={[
                      {
                        type: "heatmap",
                        z: mk.transition_matrix.matrix,
                        x: mk.transition_matrix.labels,
                        y: mk.transition_matrix.labels,
                        colorscale: "Blues",
                        zmin: 0,
                        zmax: 1,
                        text: mk.transition_matrix.matrix.map((row) => row.map((v) => v.toFixed(3))) as unknown as string[],
                        texttemplate: "%{text}",
                      },
                    ]}
                    theme={theme}
                    title="Empirical Transition Matrix P"
                    showLegend={false}
                    height={320}
                    layout={{ hovermode: "closest", yaxis: { autorange: "reversed" } }}
                  />
                </div>
                <DataTable rows={mk.regime_stats} />
              </div>
            </div>
          ) : (
            <div className="panel">{mk.reason || "Markov estimation unavailable."}</div>
          )}
        </div>
      )}
    </div>
  );
}
