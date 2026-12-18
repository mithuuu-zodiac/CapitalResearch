import { useMemo, useState } from "react";
import type { Data } from "plotly.js-dist-min";
import { AnimatedNumber } from "../components/AnimatedNumber";
import { DataTable } from "../components/DataTable";
import { getConsoleThemeColors, PlotlyChart } from "../components/PlotlyChart";
import { SubTabs } from "../components/SubTabs";
import type { AppPayload, ThemeMode } from "../types";

interface AlgoTradingViewProps {
  payload: AppPayload;
  theme: ThemeMode;
  isBusy: boolean;
  onAction: (action: string, data?: unknown) => void;
}

type AlgoTab = "Strategy Comparison" | "Entry & Exit Signals" | "Walk-Forward (OOS)" | "GARCH(1,1) Volatility";

export function AlgoTradingView({ payload, theme, isBusy, onAction }: AlgoTradingViewProps) {
  const { trading, home } = payload;
  const pal = getConsoleThemeColors(theme);
  const [subTab, setSubTab] = useState<AlgoTab>("Strategy Comparison");

  const [ticker, setTicker] = useState(trading.params?.ticker || home.valid_tickers[0] || "");
  const [mode, setMode] = useState<"long_only" | "long_short">(trading.params?.mode || "long_only");
  const [costBps, setCostBps] = useState(trading.params?.cost_bps ?? 10);
  const [slipBps, setSlipBps] = useState(trading.params?.slippage_bps ?? 5);
  const [smaFast, setSmaFast] = useState(trading.params?.sma_fast ?? 20);
  const [smaSlow, setSmaSlow] = useState(trading.params?.sma_slow ?? 50);
  const [gDist, setGDist] = useState(trading.params?.garch_dist ?? "normal");
  const [inspectStrat, setInspectStrat] = useState(trading.best_strategy || "SMA 12/26");

  if (trading.status !== "ok") {
    return (
      <div className="panel">
        <h2>No price series loaded for Algorithmic Trading</h2>
        <p style={{ marginTop: "var(--space-xs)" }}>Fetch valid tickers on Home first.</p>
      </div>
    );
  }

  const runUpdate = (overrides?: Record<string, unknown>) => {
    onAction("update_trading_params", {
      ticker,
      mode,
      cost_bps: costBps,
      slippage_bps: slipBps,
      sma_fast: smaFast,
      sma_slow: smaSlow,
      garch_dist: gDist,
      ...overrides,
    });
  };

  const eqTraces: Data[] = useMemo(
    () =>
      Object.entries(trading.equity_curves.series).map(([name, vals], i) => {
        const isBest = name === trading.best_strategy;
        const isBH = name.includes("Buy & Hold");
        return {
          type: "scatter",
          mode: "lines",
          name,
          x: trading.equity_curves.dates,
          y: vals,
          line: {
            color: isBest ? pal.accent : isBH ? pal.bench : pal.series[i % pal.series.length],
            width: isBest ? 2.4 : 1.6,
            dash: isBH ? "dash" : "solid",
          },
        };
      }),
    [trading.equity_curves, trading.best_strategy, pal]
  );

  const sigObj = trading.signals_by_strat[inspectStrat] || Object.values(trading.signals_by_strat)[0];
  const sigTraces: Data[] = useMemo(() => {
    const traces: Data[] = [
      { type: "scatter", mode: "lines", name: "Close", x: trading.price_dates, y: trading.close, line: { color: pal.cool, width: 1.8 } },
    ];
    if (inspectStrat === "SMA Crossover") {
      traces.push({ type: "scatter", mode: "lines", name: `SMA ${smaFast}`, x: trading.price_dates, y: trading.sma_fast_line, line: { color: pal.accent, width: 1.3 } });
      traces.push({ type: "scatter", mode: "lines", name: `SMA ${smaSlow}`, x: trading.price_dates, y: trading.sma_slow_line, line: { color: pal.muted, width: 1.3 } });
    } else if (inspectStrat === "SMA 12/26") {
      traces.push({ type: "scatter", mode: "lines", name: "SMA 12", x: trading.price_dates, y: trading.sma_12_line, line: { color: pal.accent, width: 1.3 } });
      traces.push({ type: "scatter", mode: "lines", name: "SMA 26", x: trading.price_dates, y: trading.sma_26_line, line: { color: pal.muted, width: 1.3 } });
    }
    if (sigObj) {
      traces.push({
        type: "scatter",
        mode: "markers",
        name: "Entry / Long Shift",
        x: sigObj.buy_dates,
        y: sigObj.buy_prices,
        marker: { symbol: "triangle-up", size: 9, color: pal.ok },
      });
      traces.push({
        type: "scatter",
        mode: "markers",
        name: "Exit / Short Shift",
        x: sigObj.sell_dates,
        y: sigObj.sell_prices,
        marker: { symbol: "triangle-down", size: 9, color: pal.bad },
      });
    }
    return traces;
  }, [trading, inspectStrat, sigObj, smaFast, smaSlow, pal]);

  const ddCompTraces: Data[] = useMemo(
    () => [
      { type: "scatter", mode: "lines", name: inspectStrat, x: trading.price_dates, y: sigObj?.drawdown || [], line: { color: pal.accent, width: 1.8 } },
      { type: "scatter", mode: "lines", name: "Buy & Hold", x: trading.price_dates, y: trading.bh_drawdown, line: { color: pal.bench, width: 1.6, dash: "dash" } },
    ],
    [trading.price_dates, trading.bh_drawdown, inspectStrat, sigObj, pal]
  );

  const wf = trading.walk_forward;
  const garch = trading.garch;

  return (
    <div>
      <section className="panel grid-5" style={{ alignItems: "end" }}>
        <div className="field">
          <label className="field-label">Target asset</label>
          <select
            className="select-control"
            value={ticker}
            onChange={(e) => {
              setTicker(e.target.value);
              runUpdate({ ticker: e.target.value });
            }}
          >
            {home.valid_tickers.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </div>

        <div className="field">
          <span className="field-label">Position mode</span>
          <div className="segmented">
            <button
              type="button"
              className={`seg-btn ${mode === "long_only" ? "seg-btn--active" : ""}`}
              onClick={() => {
                setMode("long_only");
                runUpdate({ mode: "long_only" });
              }}
            >
              Long-Only
            </button>
            <button
              type="button"
              className={`seg-btn ${mode === "long_short" ? "seg-btn--active" : ""}`}
              onClick={() => {
                setMode("long_short");
                runUpdate({ mode: "long_short" });
              }}
            >
              Long-Short
            </button>
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "var(--space-xs)" }}>
          <div className="field">
            <label className="field-label">Cost (bps)</label>
            <input type="number" className="input-control input-control--mono" value={costBps} onChange={(e) => setCostBps(Number(e.target.value))} />
          </div>
          <div className="field">
            <label className="field-label">Slip (bps)</label>
            <input type="number" className="input-control input-control--mono" value={slipBps} onChange={(e) => setSlipBps(Number(e.target.value))} />
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "var(--space-xs)" }}>
          <div className="field">
            <label className="field-label">SMA Fast</label>
            <input type="number" className="input-control input-control--mono" value={smaFast} onChange={(e) => setSmaFast(Number(e.target.value))} />
          </div>
          <div className="field">
            <label className="field-label">SMA Slow</label>
            <input type="number" className="input-control input-control--mono" value={smaSlow} onChange={(e) => setSmaSlow(Number(e.target.value))} />
          </div>
        </div>

        <button type="button" className="btn btn--primary" disabled={isBusy} onClick={() => runUpdate()}>
          {isBusy ? "Running..." : "Run Backtest"}
        </button>
      </section>

      <div className="stat-grid">
        <div className="stat-cell">
          <div className="stat-label">Top historical strategy</div>
          <div className="stat-value" style={{ fontSize: "var(--text-lg)" }}>
            {trading.best_strategy}
          </div>
          <div className="stat-note stat-note--accent">
            Sharpe {trading.best_stats.sharpe.toFixed(2)} vs B&amp;H {trading.best_stats.bh_sharpe.toFixed(2)}
          </div>
        </div>
        <div className="stat-cell">
          <div className="stat-label">Best ann. return</div>
          <div className="stat-value">
            <AnimatedNumber value={trading.best_stats.ann_return} decimals={2} suffix="%" signed />
          </div>
          <div className="stat-note stat-note--cool">Cumulative: {trading.best_stats.cum_return.toFixed(2)}%</div>
        </div>
        <div className="stat-cell">
          <div className="stat-label">Max drawdown</div>
          <div className="stat-value">
            <AnimatedNumber value={trading.best_stats.max_drawdown} decimals={2} suffix="%" />
          </div>
          <div className="stat-note stat-note--cool">B&amp;H Max DD: {trading.best_stats.bh_max_dd.toFixed(2)}%</div>
        </div>
        <div className="stat-cell">
          <div className="stat-label">Win rate and trades</div>
          <div className="stat-value">
            <AnimatedNumber value={trading.best_stats.win_rate} decimals={1} suffix="%" />
          </div>
          <div className="stat-note stat-note--cool">{trading.best_stats.n_trades} transitions</div>
        </div>
      </div>

      <SubTabs
        items={["Strategy Comparison", "Entry & Exit Signals", "Walk-Forward (OOS)", "GARCH(1,1) Volatility"]}
        active={subTab}
        onChange={setSubTab}
        layoutId="algo-subtab"
      />

      {subTab === "Strategy Comparison" && (
        <div>
          <DataTable rows={trading.summary} />
          <div className="panel">
            <PlotlyChart
              data={eqTraces}
              theme={theme}
              title={`${trading.params.ticker} Strategy Equity Curves (1.0 Initial Capital)`}
              yTitle="Wealth Multiple"
              height={420}
            />
          </div>
        </div>
      )}

      {subTab === "Entry & Exit Signals" && (
        <div>
          <div className="panel" style={{ display: "flex", alignItems: "center", gap: "var(--space-md)" }}>
            <label className="field-label">Inspect strategy signals:</label>
            <select
              className="select-control"
              style={{ maxWidth: 260 }}
              value={inspectStrat}
              onChange={(e) => setInspectStrat(e.target.value)}
            >
              {Object.keys(trading.signals_by_strat).map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </div>
          <div className="panel">
            <PlotlyChart data={sigTraces} theme={theme} title={`${trading.params.ticker} - ${inspectStrat} Executed Signals`} yTitle="Price" height={400} />
          </div>
          <div className="panel">
            <PlotlyChart data={ddCompTraces} theme={theme} title="Strategy vs Buy & Hold Drawdown (%)" yTitle="Drawdown (%)" height={320} />
          </div>
        </div>
      )}

      {subTab === "Walk-Forward (OOS)" && (
        <div>
          {wf.status === "ok" ? (
            <div>
              <div className="stat-grid">
                <div className="stat-cell">
                  <div className="stat-label">OOS Walk-Forward Return</div>
                  <div className="stat-value">
                    <AnimatedNumber value={wf.oos_cum_return} decimals={2} suffix="%" signed />
                  </div>
                  <div className="stat-note stat-note--cool">B&amp;H OOS: {wf.bh_cum_return?.toFixed(2)}%</div>
                </div>
                <div className="stat-cell">
                  <div className="stat-label">OOS Sharpe Ratio</div>
                  <div className="stat-value">
                    <AnimatedNumber value={wf.oos_sharpe} decimals={3} />
                  </div>
                  <div className="stat-note stat-note--cool">B&amp;H OOS Sharpe: {wf.bh_sharpe?.toFixed(3)}</div>
                </div>
                <div className="stat-cell">
                  <div className="stat-label">Avg Train Sharpe</div>
                  <div className="stat-value">
                    <AnimatedNumber value={wf.avg_train_sharpe} decimals={3} />
                  </div>
                  <div className="stat-note stat-note--cool">In-sample selection benchmark</div>
                </div>
                <div className="stat-cell">
                  <div className="stat-label">Sharpe Decay (Train - OOS)</div>
                  <div className="stat-value">
                    <AnimatedNumber value={wf.sharpe_decay} decimals={3} signed />
                  </div>
                  <div className={`stat-note ${(wf.sharpe_decay ?? 0) > 0.4 ? "stat-note--bad" : "stat-note--ok"}`}>
                    Lower decay = less overfitting
                  </div>
                </div>
              </div>
              <DataTable rows={wf.folds} />
              <div className="panel">
                <PlotlyChart
                  data={Object.entries(wf.equity_curve.series).map(([k, v], i) => ({
                    type: "scatter",
                    mode: "lines",
                    name: k,
                    x: wf.equity_curve.dates,
                    y: v,
                    line: { color: i === 0 ? pal.accent : pal.bench, width: i === 0 ? 2.2 : 1.7, dash: i === 0 ? "solid" : "dash" },
                  }))}
                  theme={theme}
                  title="Stitched Out-of-Sample Walk-Forward Equity"
                  yTitle="Wealth Multiple"
                  height={370}
                />
              </div>
            </div>
          ) : (
            <div className="panel">{wf.reason || "Walk-forward unavailable."}</div>
          )}
        </div>
      )}

      {subTab === "GARCH(1,1) Volatility" && (
        <div>
          <div className="panel" style={{ display: "flex", alignItems: "center", gap: "var(--space-md)" }}>
            <label className="field-label">Error distribution:</label>
            <select
              className="select-control"
              style={{ maxWidth: 180 }}
              value={gDist}
              onChange={(e) => {
                setGDist(e.target.value);
                runUpdate({ garch_dist: e.target.value });
              }}
            >
              <option value="normal">Normal</option>
              <option value="t">Student-t</option>
              <option value="skewt">Skewed-t</option>
            </select>
          </div>
          {garch.status === "ok" ? (
            <div>
              <div className="stat-grid">
                <div className="stat-cell">
                  <div className="stat-label">Latest Cond. Vol (Ann.)</div>
                  <div className="stat-value">
                    <AnimatedNumber value={garch.latest_cond_vol_ann} decimals={2} suffix="%" />
                  </div>
                  <div className="stat-note stat-note--accent">
                    {garch.regime} ({garch.vol_percentile?.toFixed(0)}th pct)
                  </div>
                </div>
                <div className="stat-cell">
                  <div className="stat-label">Persistence (alpha + beta)</div>
                  <div className="stat-value">
                    <AnimatedNumber value={garch.persistence} decimals={4} />
                  </div>
                  <div className="stat-note stat-note--cool">
                    a={garch.alpha1?.toFixed(3)}, b={garch.beta1?.toFixed(3)}
                  </div>
                </div>
                <div className="stat-cell">
                  <div className="stat-label">Unconditional Vol (Ann.)</div>
                  <div className="stat-value">
                    <AnimatedNumber value={garch.unconditional_vol_ann} decimals={2} suffix="%" />
                  </div>
                  <div className="stat-note stat-note--cool">
                    AIC {garch.aic?.toFixed(1)} / BIC {garch.bic?.toFixed(1)}
                  </div>
                </div>
                <div className="stat-cell">
                  <div className="stat-label">Ljung-Box Q^2 p</div>
                  <div className="stat-value">
                    <AnimatedNumber value={garch.lb_sq_pvalue} decimals={4} />
                  </div>
                  <div className={`stat-note ${(garch.lb_sq_pvalue ?? 0) > 0.05 ? "stat-note--ok" : "stat-note--bad"}`}>
                    p &gt; 0.05 = no residual clustering
                  </div>
                </div>
              </div>
              <div className="grid-2">
                <div className="panel">
                  <PlotlyChart
                    data={[
                      {
                        type: "scatter",
                        mode: "lines",
                        name: "GARCH(1,1) Ann. Vol (%)",
                        x: garch.cond_vol_panel.dates,
                        y: garch.cond_vol_panel.series["GARCH(1,1) Vol (%)"] || [],
                        line: { color: pal.cool, width: 1.9 },
                      },
                    ]}
                    theme={theme}
                    title={`${trading.params.ticker} GARCH(1,1) Conditional Volatility`}
                    yTitle="Annualised Vol (%)"
                    height={360}
                  />
                </div>
                <div>
                  <DataTable rows={garch.params_table} />
                  <DataTable rows={garch.forecast} maxHeight={210} />
                </div>
              </div>
            </div>
          ) : (
            <div className="panel">{garch.reason || "GARCH unavailable."}</div>
          )}
        </div>
      )}

      <div className="disclosure-box">
        Every strategy executes positions at bar t+1 (`shift(1)`) with brokerage and slippage deducted. Historical backtested performance does not guarantee future returns.
      </div>
    </div>
  );
}
