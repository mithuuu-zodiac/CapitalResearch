"""Module 5 View: Financial Econometrics (DLM, Koyck, ARDL, VAR, Johansen/VECM, GARCH & Diagnostics)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core.econometrics import (
    adf_stationarity_table,
    fit_ardl_uecm,
    fit_koyck_dlm,
    fit_restricted_almon_dlm,
    fit_unrestricted_dlm,
    fit_var_analysis,
    johansen_and_vecm,
)
from core.garch_model import fit_garch11
from ui.charts import apply_console_layout, heatmap_chart, line_comparison_chart, render_plotly
from ui.components import render_disclosure, render_empty_state, render_section_header, render_stat_strip
from ui.session_state import get_active_data


def render() -> None:
    cfg, fetch, cleaned = get_active_data()
    theme = st.session_state.get("theme_mode", "dark")

    if cleaned.simple_returns.empty:
        render_empty_state(
            "No return series available for econometric modelling",
            "Return to Home and fetch valid market data.",
        )
        return

    rets = cleaned.simple_returns.copy()
    log_p = np.log(cleaned.prices.copy())
    if not cleaned.benchmark_returns.empty:
        b_ret = cleaned.benchmark_returns.reindex(rets.index).dropna()
        b_px = cleaned.benchmark_prices.reindex(log_p.index).ffill().dropna()
        if len(b_ret) == len(rets) and len(b_px) == len(log_p):
            rets["Benchmark"] = b_ret
            log_p["Benchmark"] = np.log(b_px)

    all_cols = list(rets.columns)
    with st.container(border=True):
        ec1, ec2, ec3, ec4 = st.columns([1.2, 1.2, 1.0, 0.9])
        with ec1:
            dep_var = st.selectbox("Dependent series (Y)", options=list(cleaned.simple_returns.columns), index=0)
        with ec2:
            indep_candidates = [c for c in all_cols if c != dep_var]
            indep_var = st.selectbox(
                "Primary explanatory series (X)",
                options=indep_candidates,
                index=len(indep_candidates) - 1 if "Benchmark" in indep_candidates else 0,
            )
        with ec3:
            max_lags = st.slider("Max lag order", min_value=2, max_value=8, value=4)
        with ec4:
            ic_choice = st.selectbox("Information criterion", ["aic", "bic", "hqic"], index=0)

    tab_dlm, tab_var, tab_garch, tab_diag = st.tabs([
        "Stationarity, DLM, Koyck & ARDL",
        "VAR, Granger, IRF, FEVD & VECM",
        "GARCH(1,1) Cross-Asset Volatility",
        "Model Comparison & Diagnostics",
    ])

    with tab_dlm:
        render_section_header("Stationarity audit (Augmented Dickey-Fuller)", "Levels vs first differences across log prices")
        adf_df = adf_stationarity_table(log_p)
        st.dataframe(adf_df, use_container_width=True, hide_index=True)

        render_section_header(f"Distributed Lag & ARDL Models ({indep_var} to {dep_var})", "Short-run, long-run, mean/median/weighted lag structure")

        u_dlm = fit_unrestricted_dlm(rets[dep_var], rets[indep_var], max_lags=max_lags)
        r_dlm = fit_restricted_almon_dlm(rets[dep_var], rets[indep_var], max_lags=max_lags, poly_degree=2)
        k_dlm = fit_koyck_dlm(rets[dep_var], rets[indep_var])

        exog_cols = [c for c in all_cols if c != dep_var][:3]
        ardl_res = fit_ardl_uecm(log_p[dep_var], log_p[exog_cols], maxlag=min(max_lags, 4), maxorder=min(max_lags, 3), ic="aic" if ic_choice != "bic" else "bic")

        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Unrestricted vs Restricted (Almon) DLM**")
            if u_dlm["status"] == "ok" and r_dlm["status"] == "ok":
                st.dataframe(r_dlm["coef_table"].round(5), use_container_width=True, hide_index=True)
                f_val = r_dlm["f_stat_vs_unrestricted"]
                f_p = r_dlm["f_pvalue"]
                st.caption(
                    f"Nested F-test (H0: polynomial lag restriction holds): F = {f_val:.3f}, p = {f_p:.4f} — "
                    f"{'Polynomial restriction not rejected (p >= 0.05)' if r_dlm['restriction_valid'] else 'Unrestricted lags fit significantly better (p < 0.05)'}."
                )
            else:
                st.warning(u_dlm.get("reason", "Unable to fit DLM."))

        with c2:
            st.markdown("**Lag Distribution & Koyck Geometric Decay**")
            if k_dlm["status"] == "ok":
                render_stat_strip([
                    {"label": "Koyck lambda", "value": f"{k_dlm['lambda']:.4f}", "note": "Valid decay (0 < lambda < 1)" if k_dlm["valid_decay"] else "Non-monotonic / explosive", "tone": "cool"},
                    {"label": "Koyck Mean Lag", "value": f"{k_dlm['mean_lag']:.2f}" if np.isfinite(k_dlm["mean_lag"]) else "N/A", "note": f"Median lag: {k_dlm['median_lag']:.2f}" if np.isfinite(k_dlm["median_lag"]) else "N/A", "tone": "cool"},
                    {"label": "Short-Run (b0)", "value": f"{k_dlm['short_run']:.4f}", "note": f"p = {k_dlm['b0_pvalue']:.4f}", "tone": "accent"},
                    {"label": "Long-Run Multiplier", "value": f"{k_dlm['long_run']:.4f}" if np.isfinite(k_dlm["long_run"]) else "N/A", "note": f"DW = {k_dlm['diagnostics']['dw']:.2f}", "tone": "cool"},
                ])
                fig_k = go.Figure(go.Bar(x=k_dlm["geometric_weights"].index, y=k_dlm["geometric_weights"].values, marker_color="#5DA5E8", name="Koyck Weight"))
                fig_k = apply_console_layout(fig_k, theme_mode=theme, title="Koyck Geometric Lag Weights (k = 0..10)", y_title="Weight", height=290, show_legend=False)
                render_plotly(fig_k)
            else:
                st.warning(k_dlm.get("reason", "Koyck model unavailable."))

        if u_dlm["status"] == "ok" and r_dlm["status"] == "ok" and k_dlm["status"] == "ok":
            lag_comp = pd.DataFrame([
                {
                    "Model": "Unrestricted DLM",
                    "Short-Run Coef": round(u_dlm["short_run"], 4),
                    "Long-Run Coef": round(u_dlm["long_run"], 4),
                    "Mean Lag": round(u_dlm["mean_lag"], 2) if np.isfinite(u_dlm["mean_lag"]) else np.nan,
                    "Median Lag": round(u_dlm["median_lag"], 2) if np.isfinite(u_dlm["median_lag"]) else np.nan,
                    "Weighted Lag": round(u_dlm["weighted_lag"], 2) if np.isfinite(u_dlm["weighted_lag"]) else np.nan,
                },
                {
                    "Model": "Restricted Almon DLM",
                    "Short-Run Coef": round(r_dlm["short_run"], 4),
                    "Long-Run Coef": round(r_dlm["long_run"], 4),
                    "Mean Lag": round(r_dlm["mean_lag"], 2) if np.isfinite(r_dlm["mean_lag"]) else np.nan,
                    "Median Lag": round(r_dlm["median_lag"], 2) if np.isfinite(r_dlm["median_lag"]) else np.nan,
                    "Weighted Lag": round(r_dlm["weighted_lag"], 2) if np.isfinite(r_dlm["weighted_lag"]) else np.nan,
                },
                {
                    "Model": "Koyck DLM",
                    "Short-Run Coef": round(k_dlm["short_run"], 4),
                    "Long-Run Coef": round(k_dlm["long_run"], 4) if np.isfinite(k_dlm["long_run"]) else np.nan,
                    "Mean Lag": round(k_dlm["mean_lag"], 2) if np.isfinite(k_dlm["mean_lag"]) else np.nan,
                    "Median Lag": round(k_dlm["median_lag"], 2) if np.isfinite(k_dlm["median_lag"]) else np.nan,
                    "Weighted Lag": round(k_dlm["weighted_lag"], 2) if np.isfinite(k_dlm["weighted_lag"]) else np.nan,
                },
            ])
            st.markdown("**Lag Structure Comparison (Short-Run, Long-Run, Mean, Median, Weighted Lags)**")
            st.dataframe(lag_comp, use_container_width=True, hide_index=True)

        render_section_header("ARDL & Error-Correction Model (UECM) on log prices", f"Target: log({dep_var}) | Regressors: {', '.join(exog_cols)}")
        if ardl_res["status"] != "ok":
            st.warning(ardl_res["reason"])
        else:
            if ardl_res["i2_warning"]:
                st.warning(f"I(2)+ warning on: {', '.join(ardl_res['i2_warning'])}. ARDL bounds testing assumes series are I(0) or I(1).")
            render_stat_strip([
                {"label": "Selected ARDL Order", "value": ardl_res["order"], "note": f"N = {ardl_res['n_obs']}", "tone": "cool"},
                {"label": "Speed of Adjustment (ECT)", "value": f"{ardl_res['ect']:.4f}", "note": f"p = {ardl_res['ect_pvalue']:.4f} | Half-life: {ardl_res['half_life_bars']:.1f} bars" if np.isfinite(ardl_res["half_life_bars"]) else f"p = {ardl_res['ect_pvalue']:.4f}", "tone": "ok" if ardl_res["ect"] < 0 and ardl_res["ect_pvalue"] < 0.05 else "accent"},
                {"label": "Bounds F-Statistic", "value": f"{ardl_res['bounds_F']:.3f}" if np.isfinite(ardl_res["bounds_F"]) else "N/A", "note": f"95% bounds: [{ardl_res['bounds_I0_95']:.2f}, {ardl_res['bounds_I1_95']:.2f}]" if np.isfinite(ardl_res["bounds_I0_95"]) else "", "tone": "cool"},
                {"label": "Bounds Test Verdict", "value": "Cointegrated" if "Cointegrated" in ardl_res["bounds_verdict"] else "No / Inconclusive", "note": ardl_res["bounds_verdict"], "tone": "ok" if "Cointegrated" in ardl_res["bounds_verdict"] else "accent"},
            ])
            a1, a2 = st.columns(2)
            with a1:
                st.markdown("**Long-Run Elasticities**")
                st.dataframe(ardl_res["long_run_df"], use_container_width=True, hide_index=True)
            with a2:
                st.markdown("**Short-Run Error-Correction Dynamics**")
                st.dataframe(ardl_res["short_run_df"], use_container_width=True, hide_index=True)

    with tab_var:
        sys_cols = list(cleaned.simple_returns.columns)
        if len(sys_cols) < 2:
            st.warning("VAR and Johansen/VECM require at least 2 asset series.")
            var_res = {"status": "na"}
        else:
            render_section_header("Vector Autoregression (VAR) on stationary returns", "Lag selection, eigenvalue stability, Granger precedence, IRF & FEVD")
            irf_h = st.slider("IRF / FEVD horizon (bars)", min_value=5, max_value=20, value=10)
            var_res = fit_var_analysis(cleaned.simple_returns, maxlags=max_lags, ic=ic_choice, irf_horizon=irf_h)

            if var_res["status"] != "ok":
                st.warning(var_res["reason"])
            else:
                render_stat_strip([
                    {"label": "Optimal Lag (k_ar)", "value": str(var_res["k_ar"]), "note": f"Selected by {ic_choice.upper()}", "tone": "cool"},
                    {"label": "VAR Stability", "value": "Stable" if var_res["is_stable"] else "Unstable", "note": f"Max root modulus: {var_res['max_eigenvalue_modulus']:.4f}" if np.isfinite(var_res["max_eigenvalue_modulus"]) else "", "tone": "ok" if var_res["is_stable"] else "bad"},
                    {"label": "Portmanteau Whiteness p", "value": f"{var_res['diagnostics']['whiteness_pvalue']:.4f}" if np.isfinite(var_res["diagnostics"]["whiteness_pvalue"]) else "N/A", "note": "Residual autocorrelation check", "tone": "cool"},
                    {"label": "AIC / BIC", "value": f"{var_res['diagnostics']['aic']:.2f}", "note": f"BIC: {var_res['diagnostics']['bic']:.2f}", "tone": "cool"},
                ])

                v1, v2 = st.columns(2)
                with v1:
                    st.markdown("**Lag Order Selection Criteria**")
                    st.dataframe(var_res["lag_selection"].round(4), use_container_width=True)
                with v2:
                    render_plotly(heatmap_chart(var_res["granger_matrix"], theme_mode=theme, title="Granger Causality p-values (Row -> Column)", zmin=0.0, zmax=0.25, fmt=".3f", height=340))
                render_disclosure(
                    "Statistical Caveat: A Granger causality p-value < 0.05 indicates predictive precedence (lagged X improves forecast of Y), "
                    "not structural economic causality. Shared macro shocks or omitted factors can generate correlation and predictive lead-lag without true causation."
                )

                c_irf, c_fevd = st.columns(2)
                vars_list = var_res["variables"]
                with c_irf:
                    impulse_v = st.selectbox("Impulse shock variable", options=vars_list, index=0)
                    imp_idx = vars_list.index(impulse_v)
                    irf_arr = var_res["orth_irfs"][:, :, imp_idx]
                    irf_df = pd.DataFrame(irf_arr, index=np.arange(irf_arr.shape[0]), columns=vars_list)
                    render_plotly(line_comparison_chart(irf_df, theme_mode=theme, title=f"Orthogonalised IRF to 1-SD Shock in {impulse_v}", y_title="Response", height=360))
                with c_fevd:
                    target_v = st.selectbox("FEVD target variable", options=vars_list, index=0)
                    tgt_idx = vars_list.index(target_v)
                    fevd_arr = var_res["fevd_decomp"][tgt_idx] * 100.0
                    fevd_df = pd.DataFrame(fevd_arr, index=np.arange(1, fevd_arr.shape[0] + 1), columns=vars_list)
                    fig_fevd = go.Figure()
                    for col in fevd_df.columns:
                        fig_fevd.add_trace(go.Bar(x=fevd_df.index, y=fevd_df[col], name=col))
                    fig_fevd = apply_console_layout(fig_fevd, theme_mode=theme, title=f"FEVD for {target_v} (%)", x_title="Horizon", y_title="Variance Share (%)", height=360)
                    fig_fevd.update_layout(barmode="stack")
                    render_plotly(fig_fevd)

            render_section_header("Johansen cointegration & VECM on log price levels", "Long-run equilibrium vectors (beta) and error-correction speeds (alpha)")
            vecm_res = johansen_and_vecm(np.log(cleaned.prices), det_order=0, k_ar_diff=max(1, min(max_lags - 1, 3)))
            if "johansen_table" in vecm_res:
                st.dataframe(vecm_res["johansen_table"], use_container_width=True, hide_index=True)
            if vecm_res["status"] == "ok":
                j1, j2 = st.columns(2)
                with j1:
                    st.markdown("**Cointegrating Vectors (Long-Run Equilibrium, beta)**")
                    st.dataframe(vecm_res["beta_df"], use_container_width=True)
                with j2:
                    st.markdown("**Error-Correction Adjustment Speeds (alpha)**")
                    st.dataframe(vecm_res["alpha_df"], use_container_width=True)
            else:
                st.info(vecm_res.get("reason", "No cointegration detected."))

    with tab_garch:
        render_section_header("GARCH(1,1) conditional volatility across universe", "Volatility clustering, persistence (alpha + beta), and current regime")
        garch_rows = []
        vol_panel = {}
        for t in cleaned.simple_returns.columns:
            g = fit_garch11(cleaned.simple_returns[t], periods_per_year=cfg.periods_per_year)
            if g["status"] == "ok":
                vol_panel[t] = g["cond_vol_series"]
                garch_rows.append({
                    "Ticker": t,
                    "Latest Cond. Vol (%)": round(g["latest_cond_vol_ann"], 2),
                    "Unconditional Vol (%)": round(g["unconditional_vol_ann"], 2),
                    "Omega": round(g["omega"], 5),
                    "Alpha[1]": round(g["alpha1"], 4),
                    "Beta[1]": round(g["beta1"], 4),
                    "Persistence": round(g["persistence"], 4),
                    "Vol Percentile": round(g["vol_percentile"], 1),
                    "Regime": g["regime"],
                    "AIC": round(g["aic"], 1),
                    "BIC": round(g["bic"], 1),
                })
        if garch_rows:
            st.dataframe(pd.DataFrame(garch_rows), use_container_width=True, hide_index=True)
            render_plotly(line_comparison_chart(pd.DataFrame(vol_panel), theme_mode=theme, title="Annualised GARCH(1,1) Conditional Volatility (%)", y_title="Volatility (%)", height=410))
        else:
            st.warning("Insufficient observations across selected tickers for GARCH(1,1) estimation.")

    with tab_diag:
        render_section_header("Econometric model diagnostics & comparison", "AIC, BIC, residual autocorrelation, normality, heteroskedasticity & VIF")
        comp_rows = []
        for label, obj in [
            (f"Unrestricted DLM ({indep_var}->{dep_var})", u_dlm),
            (f"Restricted Almon DLM ({indep_var}->{dep_var})", r_dlm),
            (f"Koyck DLM ({indep_var}->{dep_var})", k_dlm),
            (f"ARDL / UECM (log {dep_var})", ardl_res),
        ]:
            if obj.get("status") == "ok":
                d = obj["diagnostics"]
                comp_rows.append({
                    "Model": label,
                    "AIC": round(d.get("aic", np.nan), 2),
                    "BIC": round(d.get("bic", np.nan), 2),
                    "R-squared": round(d.get("r2", np.nan), 4),
                    "Ljung-Box p (Serial Corr)": round(d.get("lb_pvalue", np.nan), 4),
                    "Jarque-Bera p (Normality)": round(d.get("jb_pvalue", np.nan), 4),
                    "Breusch-Pagan p (Homosk.)": round(d.get("bp_pvalue", np.nan), 4),
                    "Max VIF": round(d.get("max_vif", np.nan), 2),
                })
        if var_res.get("status") == "ok":
            vd = var_res["diagnostics"]
            comp_rows.append({
                "Model": f"VAR({var_res['k_ar']}) System",
                "AIC": round(vd["aic"], 2),
                "BIC": round(vd["bic"], 2),
                "R-squared": np.nan,
                "Ljung-Box p (Serial Corr)": round(vd["whiteness_pvalue"], 4) if np.isfinite(vd["whiteness_pvalue"]) else np.nan,
                "Jarque-Bera p (Normality)": round(vd["normality_pvalue"], 4) if np.isfinite(vd["normality_pvalue"]) else np.nan,
                "Breusch-Pagan p (Homosk.)": np.nan,
                "Max VIF": np.nan,
            })

        if comp_rows:
            st.dataframe(pd.DataFrame(comp_rows), use_container_width=True, hide_index=True)
        render_disclosure(
            "Diagnostic Guide: Lower AIC/BIC indicates superior parsimonious fit within comparable dependent variables. "
            "Ljung-Box / Whiteness p > 0.05 suggests white-noise residuals; VIF < 5 indicates low multicollinearity."
        )
