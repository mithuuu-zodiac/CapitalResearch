import { useMemo, useState } from "react";
import type { Data } from "plotly.js-dist-min";
import { AnimatedNumber } from "../components/AnimatedNumber";
import { DataTable } from "../components/DataTable";
import { getConsoleThemeColors, PlotlyChart } from "../components/PlotlyChart";
import { SubTabs } from "../components/SubTabs";
import type { AppPayload, ThemeMode } from "../types";

interface EconometricsViewProps {
  payload: AppPayload;
  theme: ThemeMode;
  isBusy: boolean;
  onAction: (action: string, data?: unknown) => void;
}

type EconTab = "Stationarity, DLM & ARDL" | "VAR, Granger, IRF & VECM" | "GARCH(1,1) Cross-Asset" | "Diagnostics & Comparison";

export function EconometricsView({ payload, theme, isBusy, onAction }: EconometricsViewProps) {
  const { econometrics } = payload;
  const pal = getConsoleThemeColors(theme);
  const [subTab, setSubTab] = useState<EconTab>("Stationarity, DLM & ARDL");

  const [depVar, setDepVar] = useState(econometrics.params?.dep_var || "");
  const [indepVar, setIndepVar] = useState(econometrics.params?.indep_var || "");
  const [maxLags, setMaxLags] = useState(econometrics.params?.max_lags ?? 4);
  const [ic, setIc] = useState(econometrics.params?.ic ?? "aic");

  const [impulseVar, setImpulseVar] = useState(econometrics.var?.variables?.[0] || "");
  const [fevdTarget, setFevdTarget] = useState(econometrics.var?.variables?.[0] || "");

  if (econometrics.status !== "ok") {
    return (
      <div className="panel">
        <h2>No return series available for econometrics</h2>
        <p style={{ marginTop: "var(--space-xs)" }}>Fetch valid tickers on Home first.</p>
      </div>
    );
  }

  const runEcon = () => {
    onAction("update_econ_params", {
      dep_var: depVar,
      indep_var: indepVar,
      max_lags: maxLags,
      ic,
    });
  };

  const koyck = econometrics.koyck;
  const ardl = econometrics.ardl;
  const varData = econometrics.var;
  const vecm = econometrics.vecm;

  const irfTraces: Data[] = useMemo(() => {
    if (varData.status !== "ok" || !varData.orth_irfs) return [];
    const vars = varData.variables;
    const impIdx = Math.max(0, vars.indexOf(impulseVar || vars[0]));
    const steps = varData.orth_irfs.map((_, h) => h);
    return vars.map((vName, vIdx) => ({
      type: "scatter",
      mode: "lines",
      name: vName,
      x: steps,
      y: varData.orth_irfs!.map((mat) => mat[vIdx][impIdx]),
      line: { color: pal.series[vIdx % pal.series.length], width: 1.9 },
    }));
  }, [varData, impulseVar, pal]);

  const fevdTraces: Data[] = useMemo(() => {
    if (varData.status !== "ok" || !varData.fevd_decomp) return [];
    const vars = varData.variables;
    const tgtIdx = Math.max(0, vars.indexOf(fevdTarget || vars[0]));
    const horizonMat = varData.fevd_decomp[tgtIdx];
    const horizons = horizonMat.map((_, h) => h + 1);
    return vars.map((shockName, sIdx) => ({
      type: "bar",
      name: shockName,
      x: horizons,
      y: horizonMat.map((row) => row[sIdx] * 100),
      marker: { color: pal.series[sIdx % pal.series.length] },
    }));
  }, [varData, fevdTarget, pal]);

  const garchPanelTraces: Data[] = useMemo(
    () =>
      Object.entries(econometrics.garch_panel.series).map(([k, v], i) => ({
        type: "scatter",
        mode: "lines",
        name: k,
        x: econometrics.garch_panel.dates,
        y: v,
        line: { color: pal.series[i % pal.series.length], width: 1.8 },
      })),
    [econometrics.garch_panel, pal]
  );

  return (
    <div>
      <section className="panel grid-5" style={{ alignItems: "end" }}>
        <div className="field">
          <label className="field-label">Dependent (Y)</label>
          <select className="select-control" value={depVar} onChange={(e) => setDepVar(e.target.value)}>
            {econometrics.params.asset_options.map((a) => (
              <option key={a} value={a}>
                {a}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label className="field-label">Explanatory (X)</label>
          <select className="select-control" value={indepVar} onChange={(e) => setIndepVar(e.target.value)}>
            {econometrics.params.exog_options
              .filter((x) => x !== depVar)
              .map((x) => (
                <option key={x} value={x}>
                  {x}
                </option>
              ))}
          </select>
        </div>
        <div className="field">
          <label className="field-label">
            Max lag order: <span className="measured-mono">{maxLags}</span>
          </label>
          <input type="range" min={2} max={8} value={maxLags} onChange={(e) => setMaxLags(Number(e.target.value))} className="range-slider" />
        </div>
        <div className="field">
          <label className="field-label">Criterion</label>
          <select className="select-control" value={ic} onChange={(e) => setIc(e.target.value)}>
            <option value="aic">AIC</option>
            <option value="bic">BIC</option>
            <option value="hqic">HQIC</option>
          </select>
        </div>
        <button type="button" className="btn btn--primary" disabled={isBusy} onClick={runEcon}>
          {isBusy ? "Estimating..." : "Estimate Models"}
        </button>
      </section>

      <SubTabs
        items={["Stationarity, DLM & ARDL", "VAR, Granger, IRF & VECM", "GARCH(1,1) Cross-Asset", "Diagnostics & Comparison"]}
        active={subTab}
        onChange={setSubTab}
        layoutId="econ-subtab"
      />

      {subTab === "Stationarity, DLM & ARDL" && (
        <div>
          <div className="section-header" style={{ marginTop: 0 }}>
            <h3>Augmented Dickey-Fuller Stationarity Audit (Log Prices)</h3>
          </div>
          <DataTable rows={econometrics.adf} />

          <div className="section-header">
            <h3>
              Distributed Lag Models ({econometrics.params.indep_var} to {econometrics.params.dep_var})
            </h3>
            <span className="section-caption">Unrestricted DLM, Restricted Almon DLM, and Koyck Geometric Decay</span>
          </div>

          <div className="grid-2">
            <div>
              {econometrics.almon.status === "ok" ? (
                <div>
                  <DataTable rows={econometrics.almon.coef_table} />
                  <div className="disclosure-box" style={{ marginTop: 0 }}>
                    Nested F-test (H0: smooth polynomial lag restriction): F = {econometrics.almon.f_stat?.toFixed(3)}, p ={" "}
                    {econometrics.almon.f_pvalue?.toFixed(4)} —{" "}
                    {econometrics.almon.restriction_valid
                      ? "Restriction not rejected (p >= 0.05)"
                      : "Unrestricted lags fit significantly better (p < 0.05)"}
                    .
                  </div>
                </div>
              ) : (
                <div className="panel">Almon DLM unavailable.</div>
              )}
            </div>

            <div>
              {koyck.status === "ok" ? (
                <div>
                  <div className="stat-grid">
                    <div className="stat-cell">
                      <div className="stat-label">Koyck lambda</div>
                      <div className="stat-value">
                        <AnimatedNumber value={koyck.lambda} decimals={4} />
                      </div>
                      <div className="stat-note stat-note--cool">{koyck.valid_decay ? "Valid decay (0<λ<1)" : "Non-monotonic"}</div>
                    </div>
                    <div className="stat-cell">
                      <div className="stat-label">Mean / Median Lag</div>
                      <div className="stat-value">
                        <AnimatedNumber value={koyck.mean_lag} decimals={2} />
                      </div>
                      <div className="stat-note stat-note--cool">Median: {koyck.median_lag?.toFixed(2) ?? "N/A"}</div>
                    </div>
                    <div className="stat-cell">
                      <div className="stat-label">Short-Run (b0)</div>
                      <div className="stat-value">
                        <AnimatedNumber value={koyck.short_run} decimals={4} />
                      </div>
                      <div className="stat-note stat-note--accent">p = {koyck.b0_pvalue?.toFixed(4)}</div>
                    </div>
                    <div className="stat-cell">
                      <div className="stat-label">Long-Run Multiplier</div>
                      <div className="stat-value">
                        <AnimatedNumber value={koyck.long_run} decimals={4} />
                      </div>
                      <div className="stat-note stat-note--cool">DW = {koyck.dw?.toFixed(2)}</div>
                    </div>
                  </div>
                  <div className="panel">
                    <PlotlyChart
                      data={[
                        {
                          type: "bar",
                          name: "Geometric Lag Weight",
                          x: koyck.weights.map((w) => w.Lag),
                          y: koyck.weights.map((w) => w.Weight),
                          marker: { color: pal.cool },
                        },
                      ]}
                      theme={theme}
                      title="Koyck Geometric Lag Weights (k = 0..10)"
                      yTitle="Weight"
                      showLegend={false}
                      height={260}
                    />
                  </div>
                </div>
              ) : (
                <div className="panel">Koyck model unavailable.</div>
              )}
            </div>
          </div>

          <div className="section-header">
            <h3>Lag Structure Comparison</h3>
          </div>
          <DataTable rows={econometrics.lag_comparison} />

          <div className="section-header">
            <h3>ARDL and Error-Correction Model (UECM) on Log Prices</h3>
            <span className="section-caption">
              Target: log({econometrics.params.dep_var}) | Regressors: {ardl.exog_cols.join(", ")}
            </span>
          </div>
          {ardl.status === "ok" ? (
            <div>
              <div className="stat-grid">
                <div className="stat-cell">
                  <div className="stat-label">Selected ARDL Order</div>
                  <div className="stat-value" style={{ fontSize: "var(--text-lg)" }}>
                    {ardl.order}
                  </div>
                  <div className="stat-note stat-note--cool">N = {ardl.n_obs}</div>
                </div>
                <div className="stat-cell">
                  <div className="stat-label">Speed of Adjustment (ECT)</div>
                  <div className="stat-value">
                    <AnimatedNumber value={ardl.ect} decimals={4} />
                  </div>
                  <div className="stat-note stat-note--ok">
                    p = {ardl.ect_pvalue?.toFixed(4)} | Half-life: {ardl.half_life_bars?.toFixed(1) ?? "N/A"} bars
                  </div>
                </div>
                <div className="stat-cell">
                  <div className="stat-label">Bounds F-Statistic</div>
                  <div className="stat-value">
                    <AnimatedNumber value={ardl.bounds_F} decimals={3} />
                  </div>
                  <div className="stat-note stat-note--cool">
                    95% bounds: [{ardl.bounds_I0_95?.toFixed(2)}, {ardl.bounds_I1_95?.toFixed(2)}]
                  </div>
                </div>
                <div className="stat-cell">
                  <div className="stat-label">Bounds Test Verdict</div>
                  <div className="stat-value" style={{ fontSize: "var(--text-base)" }}>
                    {ardl.bounds_verdict}
                  </div>
                </div>
              </div>
              <div className="grid-2">
                <DataTable rows={ardl.long_run} />
                <DataTable rows={ardl.short_run} maxHeight={280} />
              </div>
            </div>
          ) : (
            <div className="panel">{ardl.reason || "ARDL unavailable."}</div>
          )}
        </div>
      )}

      {subTab === "VAR, Granger, IRF & VECM" && (
        <div>
          {varData.status === "ok" ? (
            <div>
              <div className="stat-grid">
                <div className="stat-cell">
                  <div className="stat-label">Optimal VAR Lag (k_ar)</div>
                  <div className="stat-value">{varData.k_ar}</div>
                  <div className="stat-note stat-note--cool">Selected by {econometrics.params.ic.toUpperCase()}</div>
                </div>
                <div className="stat-cell">
                  <div className="stat-label">Stability (Unit Circle)</div>
                  <div className="stat-value">{varData.is_stable ? "Stable" : "Unstable"}</div>
                  <div className={`stat-note ${varData.is_stable ? "stat-note--ok" : "stat-note--bad"}`}>
                    Max root modulus: {varData.max_modulus?.toFixed(4)}
                  </div>
                </div>
                <div className="stat-cell">
                  <div className="stat-label">Portmanteau Whiteness p</div>
                  <div className="stat-value">
                    <AnimatedNumber value={varData.whiteness_p} decimals={4} />
                  </div>
                  <div className="stat-note stat-note--cool">Residual serial correlation</div>
                </div>
                <div className="stat-cell">
                  <div className="stat-label">AIC / BIC</div>
                  <div className="stat-value">
                    <AnimatedNumber value={varData.aic} decimals={2} />
                  </div>
                  <div className="stat-note stat-note--cool">BIC: {varData.bic?.toFixed(2)}</div>
                </div>
              </div>

              <div className="grid-2">
                <DataTable rows={varData.lag_selection} />
                <div className="panel">
                  <PlotlyChart
                    data={[
                      {
                        type: "heatmap",
                        z: (varData.granger_matrix || []).map((row) =>
                          row.map((v) => (v === null ? 1.0 : Number(v)))
                        ),
                        x: varData.variables,
                        y: varData.variables,
                        colorscale: "Blues",
                        reversescale: true,
                        zmin: 0,
                        zmax: 0.25,
                        text: (varData.granger_matrix || []).map((row) =>
                          row.map((v) => (v === null ? "-" : Number(v).toFixed(3)))
                        ) as unknown as string[],
                        texttemplate: "%{text}",
                        textfont: { family: "IBM Plex Mono, Plus Jakarta Sans, monospace", size: 11 },
                      },
                    ]}
                    theme={theme}
                    title="Granger Causality p-values (Row -> Column)"
                    showLegend={false}
                    height={330}
                    layout={{ hovermode: "closest", yaxis: { autorange: "reversed" } }}
                  />
                </div>
              </div>

              <div className="disclosure-box" style={{ marginTop: 0, marginBottom: "var(--space-md)" }}>
                Statistical Caveat: A Granger causality p-value &lt; 0.05 indicates predictive precedence (lagged X helps forecast Y), not structural economic causation.
              </div>

              <div className="grid-2">
                <div className="panel">
                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "var(--space-xs)" }}>
                    <span className="field-label">Impulse shock variable</span>
                    <select
                      className="select-control"
                      style={{ width: 180 }}
                      value={impulseVar || varData.variables[0]}
                      onChange={(e) => setImpulseVar(e.target.value)}
                    >
                      {varData.variables.map((v) => (
                        <option key={v} value={v}>
                          {v}
                        </option>
                      ))}
                    </select>
                  </div>
                  <PlotlyChart
                    data={irfTraces}
                    theme={theme}
                    title={`Orthogonalised IRF to 1-SD Shock in ${impulseVar || varData.variables[0]}`}
                    xTitle="Horizon"
                    yTitle="Response"
                    height={340}
                  />
                </div>

                <div className="panel">
                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "var(--space-xs)" }}>
                    <span className="field-label">FEVD target variable</span>
                    <select
                      className="select-control"
                      style={{ width: 180 }}
                      value={fevdTarget || varData.variables[0]}
                      onChange={(e) => setFevdTarget(e.target.value)}
                    >
                      {varData.variables.map((v) => (
                        <option key={v} value={v}>
                          {v}
                        </option>
                      ))}
                    </select>
                  </div>
                  <PlotlyChart
                    data={fevdTraces}
                    theme={theme}
                    title={`FEVD for ${fevdTarget || varData.variables[0]} (%)`}
                    xTitle="Horizon"
                    yTitle="Variance Share (%)"
                    height={340}
                    layout={{ barmode: "stack" }}
                  />
                </div>
              </div>
            </div>
          ) : (
            <div className="panel">{varData.reason || "VAR requires at least 2 assets."}</div>
          )}

          <div className="section-header">
            <h3>Johansen Cointegration and VECM (Log Price Levels)</h3>
          </div>
          <DataTable rows={vecm.johansen_table} />
          {vecm.status === "ok" ? (
            <div className="grid-2">
              <div>
                <div className="section-header" style={{ marginTop: 0 }}>
                  <h3>Cointegrating Vectors (beta)</h3>
                </div>
                <DataTable rows={vecm.beta} />
              </div>
              <div>
                <div className="section-header" style={{ marginTop: 0 }}>
                  <h3>Adjustment Speeds (alpha)</h3>
                </div>
                <DataTable rows={vecm.alpha} />
              </div>
            </div>
          ) : (
            <div className="disclosure-box">{vecm.reason || "No cointegrating rank detected at 5%."}</div>
          )}
        </div>
      )}

      {subTab === "GARCH(1,1) Cross-Asset" && (
        <div>
          {econometrics.garch_table.length > 0 && <DataTable rows={econometrics.garch_table} />}
          {garchPanelTraces.length > 0 ? (
            <div className="panel">
              <PlotlyChart
                data={garchPanelTraces}
                theme={theme}
                title="Annualised GARCH(1,1) Conditional Volatility (%)"
                yTitle="Volatility (%)"
                height={400}
              />
            </div>
          ) : (
            <div className="panel">
              <h3>GARCH(1,1) estimates are unavailable</h3>
              <p style={{ marginTop: "var(--space-xs)" }}>
                The model needs the Python 'arch' package and at least 50 valid return observations per asset.
                Confirm the dependency has been installed by Streamlit Cloud, then restart or redeploy the app.
              </p>
            </div>
          )}
        </div>
      )}

      {subTab === "Diagnostics & Comparison" && (
        <div>
          <DataTable rows={econometrics.diagnostics_table} />
          <div className="disclosure-box">
            Diagnostic Guide: Lower AIC/BIC indicates superior parsimonious fit across models sharing the same dependent variable. Ljung-Box p &gt; 0.05 indicates white-noise residuals; VIF &lt; 5 indicates low multicollinearity.
          </div>
        </div>
      )}
    </div>
  );
}
