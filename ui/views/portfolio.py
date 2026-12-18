"""Module 3 View: Portfolio Analytics, Optimisation, Risk Decomposition, Goal Programming & Markov Regimes."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config.settings import APPETITE_PROFILE
from core.feature_engineering import compute_drawdowns, compute_rolling_metrics
from core.portfolio_optimization import (
    compare_portfolios,
    compute_efficient_frontier,
    correlation_and_covariance,
    equal_weight_portfolio,
    exploratory_metrics,
    goal_programming_allocation,
    markov_regime_analysis,
    max_return_constrained_portfolio,
    max_sharpe_portfolio,
    mean_reversion_portfolio,
    min_variance_portfolio,
    portfolio_risk_report,
    simulate_random_portfolios,
)
from ui.charts import (
    apply_console_layout,
    efficient_frontier_chart,
    heatmap_chart,
    line_comparison_chart,
    render_plotly,
    stacked_weights_chart,
)
from ui.components import render_disclosure, render_empty_state, render_section_header, render_stat_strip
from ui.session_state import get_active_data


def render() -> None:
    cfg, fetch, cleaned = get_active_data()
    theme = st.session_state.get("theme_mode", "dark")

    if cleaned.simple_returns.empty or len(cleaned.simple_returns.columns) < 2:
        render_empty_state(
            "Portfolio module requires at least 2 valid assets",
            "Return to Home and ensure at least 2 valid Yahoo Finance tickers are loaded.",
        )
        return

    rets = cleaned.simple_returns
    prices = cleaned.prices
    ppy = cfg.periods_per_year
    rf = cfg.risk_free_rate

    with st.container(border=True):
        c_con1, c_con2, c_con3 = st.columns([1.2, 1.2, 1.8])
        with c_con1:
            max_w_cap = st.slider(
                "Max single-asset weight (%)",
                min_value=25,
                max_value=100,
                value=int(float(APPETITE_PROFILE[cfg.risk_appetite]["max_single_weight"]) * 100),
                step=5,
            ) / 100.0
        with c_con2:
            target_vol_cap = st.slider(
                "Max volatility constraint (% p.a.)",
                min_value=10,
                max_value=50,
                value=int(float(APPETITE_PROFILE[cfg.risk_appetite]["target_vol_cap"]) * 100),
                step=1,
            ) / 100.0
        with c_con3:
            st.caption(
                f"Active risk profile: {cfg.risk_appetite} (annualised at {ppy} periods/year, risk-free rate {rf*100:.2f}%)."
            )

    p_minvar = min_variance_portfolio(rets, rf=rf, periods_per_year=ppy, max_weight=max_w_cap)
    p_sharpe = max_sharpe_portfolio(rets, rf=rf, periods_per_year=ppy, max_weight=max_w_cap)
    p_maxret = max_return_constrained_portfolio(rets, target_ann_vol=target_vol_cap, rf=rf, periods_per_year=ppy, max_weight=max_w_cap)
    p_eq = equal_weight_portfolio(rets, rf=rf, periods_per_year=ppy)
    p_mr = mean_reversion_portfolio(prices, rets, rf=rf, periods_per_year=ppy, max_weight=max_w_cap)
    all_ports = [p_minvar, p_sharpe, p_maxret, p_eq, p_mr]

    tab_exp, tab_opt, tab_risk, tab_presc = st.tabs([
        "Exploratory Analysis",
        "Optimisation & Efficient Frontier",
        "Advanced Risk & Diversification",
        "Goal Programming & Markov Regimes",
    ])

    with tab_exp:
        render_section_header("Exploratory return & risk diagnostics", f"Annualised at {ppy} periods/year, Rf = {rf*100:.2f}%")
        exp_df = exploratory_metrics(rets, rf=rf, periods_per_year=ppy, benchmark_returns=cleaned.benchmark_returns)
        st.dataframe(exp_df.round(3), use_container_width=True)

        c1, c2 = st.columns(2)
        corr, cov_ann = correlation_and_covariance(rets, periods_per_year=ppy)
        with c1:
            render_plotly(heatmap_chart(corr, theme_mode=theme, title="Asset Return Correlation Matrix", zmin=-1.0, zmax=1.0))
        with c2:
            st.markdown("**Annualised Covariance Matrix**")
            st.dataframe(cov_ann.round(4), use_container_width=True)

        dd_df, _ = compute_drawdowns(rets)
        roll_win = max(min(ppy // 4, len(rets) // 3), 10)
        roll_ret, roll_vol = compute_rolling_metrics(rets, window=roll_win, periods_per_year=ppy)

        c3, c4 = st.columns(2)
        with c3:
            render_plotly(line_comparison_chart(dd_df * 100.0, theme_mode=theme, title="Historical Drawdowns (%)", y_title="Drawdown (%)"))
        with c4:
            render_plotly(line_comparison_chart(roll_vol.dropna() * 100.0, theme_mode=theme, title=f"Rolling {roll_win}-Bar Annualised Volatility (%)", y_title="Vol (%)"))

        render_plotly(line_comparison_chart(roll_ret.dropna() * 100.0, theme_mode=theme, title=f"Rolling {roll_win}-Bar Annualised Return (%)", y_title="Return (%)"))

    with tab_opt:
        comp_df, preferred_name, rationale = compare_portfolios(all_ports, risk_appetite=cfg.risk_appetite)
        render_section_header("Portfolio optimisation & efficient frontier", f"Preferred for {cfg.risk_appetite} appetite: {preferred_name}")
        render_disclosure(rationale)

        st.dataframe(comp_df, use_container_width=True, hide_index=True)

        weights_df = pd.DataFrame({p.name: p.weights for p in all_ports}).T
        c_left, c_right = st.columns([1.15, 1])
        with c_left:
            ef_df = compute_efficient_frontier(rets, rf=rf, periods_per_year=ppy, n_points=30, max_weight=max_w_cap)
            mc_df = simulate_random_portfolios(rets, rf=rf, periods_per_year=ppy, n_portfolios=1200)
            render_plotly(efficient_frontier_chart(mc_df, ef_df, all_ports, theme_mode=theme))
        with c_right:
            render_plotly(stacked_weights_chart(weights_df, theme_mode=theme))
            selected_alloc = st.selectbox("Inspect capital deployment for portfolio", options=[p.name for p in all_ports], index=1)
            chosen_obj = next(p for p in all_ports if p.name == selected_alloc)
            deploy_df = pd.DataFrame({
                "Ticker": chosen_obj.weights.index,
                "Weight (%)": np.round(chosen_obj.weights.values * 100.0, 2),
                "Capital Allocation": np.round(chosen_obj.weights.values * cfg.investment_amount, 2),
            })
            st.dataframe(deploy_df, use_container_width=True, hide_index=True)

    with tab_risk:
        render_section_header("VaR, CVaR, concentration & Euler risk contribution", "Decompose portfolio volatility into individual asset risk shares")
        risk_target = st.selectbox("Select portfolio for risk decomposition", options=[p.name for p in all_ports], index=1, key="risk_port_sel")
        target_alloc = next(p for p in all_ports if p.name == risk_target)
        rep = portfolio_risk_report(rets, target_alloc.weights, rf=rf, periods_per_year=ppy)
        smry = rep["summary"]

        render_stat_strip([
            {"label": "Hist. VaR (95%)", "value": f"{smry['Hist VaR 95% (%)']:.2f}%", "note": f"Parametric: {smry['Parametric VaR 95% (%)']:.2f}%", "tone": "bad"},
            {"label": "Hist. CVaR (95%)", "value": f"{smry['Hist CVaR 95% (%)']:.2f}%", "note": f"99% CVaR: {smry['Hist CVaR 99% (%)']:.2f}%", "tone": "bad"},
            {"label": "Diversification ratio", "value": f"{smry['Diversification Ratio']:.2f}x", "note": f"Vol reduction: {smry['Diversification Vol Reduction (%)']:.1f}%", "tone": "ok"},
            {"label": "Concentration (HHI)", "value": f"{smry['HHI Concentration']:.3f}", "note": f"Effective N: {smry['Effective N Assets']:.2f} assets", "tone": "cool"},
        ])

        rc_df = rep["contributions"]
        c_r1, c_r2 = st.columns([1.1, 1])
        with c_r1:
            st.dataframe(rc_df.round(3), use_container_width=True, hide_index=True)
        with c_r2:
            fig_rc = go.Figure()
            fig_rc.add_trace(go.Bar(x=rc_df["Asset"], y=rc_df["Weight (%)"], name="Capital Weight (%)", marker_color="#5DA5E8"))
            fig_rc.add_trace(go.Bar(x=rc_df["Asset"], y=rc_df["Risk Share (%)"], name="Risk Contribution (%)", marker_color="#E6A83A"))
            fig_rc = apply_console_layout(fig_rc, theme_mode=theme, title="Capital Weight vs Risk Contribution (%)", y_title="Share (%)", height=370)
            fig_rc.update_layout(barmode="group")
            render_plotly(fig_rc)

    with tab_presc:
        render_section_header("Prescriptive goal programming", "Multi-objective allocation minimising weighted goal shortfalls")
        g1, g2, g3, g4 = st.columns(4)
        with g1:
            gp_ret = st.number_input("Target Return (% p.a.)", min_value=2.0, max_value=60.0, value=16.0, step=1.0) / 100.0
        with g2:
            gp_vol = st.number_input("Max Volatility (% p.a.)", min_value=5.0, max_value=60.0, value=22.0, step=1.0) / 100.0
        with g3:
            gp_w = st.number_input("Max Single Weight (%)", min_value=20.0, max_value=100.0, value=40.0, step=5.0) / 100.0
        with g4:
            gp_cvar = st.number_input("Max Bar CVaR 95% Loss (%)", min_value=0.5, max_value=20.0, value=3.5, step=0.25) / 100.0

        gp_res = goal_programming_allocation(
            rets,
            rf=rf,
            periods_per_year=ppy,
            target_ann_return=gp_ret,
            max_ann_vol=gp_vol,
            max_single_weight=gp_w,
            max_period_cvar95=gp_cvar,
            risk_appetite=cfg.risk_appetite,
        )
        gp_alloc = gp_res["allocation"]

        col_ga, col_gb = st.columns([1.2, 1])
        with col_ga:
            st.markdown("**Goal Attainment Audit**")
            st.dataframe(gp_res["goal_audit"], use_container_width=True, hide_index=True)
        with col_gb:
            st.markdown(f"**Goal-Programmed Weights (Sharpe {gp_alloc.sharpe:.2f})**")
            gp_w_df = pd.DataFrame({
                "Ticker": gp_alloc.weights.index,
                "Weight (%)": np.round(gp_alloc.weights.values * 100.0, 2),
                "Amount": np.round(gp_alloc.weights.values * cfg.investment_amount, 0),
            })
            st.dataframe(gp_w_df, use_container_width=True, hide_index=True)

        render_section_header("Markov Chain volatility regime analysis", "3-state transition probabilities, stationary equilibrium, and expected regime duration")
        regime_series_opt = st.selectbox(
            "Select series for Markov regime estimation",
            options=[f"Portfolio ({p_sharpe.name})"] + list(rets.columns),
            index=0,
        )
        if regime_series_opt.startswith("Portfolio"):
            r_target = pd.Series(rets.values @ p_sharpe.weights.values, index=rets.index)
        else:
            r_target = rets[regime_series_opt]

        mk = markov_regime_analysis(r_target, periods_per_year=ppy)
        if mk["status"] != "ok":
            st.warning(mk["reason"])
        else:
            render_stat_strip([
                {"label": "Current regime", "value": mk["current_regime"], "note": "Latest causal trailing vol state", "tone": "accent"},
                {"label": "Next-bar Calm prob", "value": f"{mk['next_step_probs'].iloc[0]*100:.1f}%", "note": "State 0 transition", "tone": "ok"},
                {"label": "Next-bar Normal prob", "value": f"{mk['next_step_probs'].iloc[1]*100:.1f}%", "note": "State 1 transition", "tone": "cool"},
                {"label": "Next-bar Stress prob", "value": f"{mk['next_step_probs'].iloc[2]*100:.1f}%", "note": "State 2 transition", "tone": "bad"},
            ])
            m1, m2 = st.columns(2)
            with m1:
                render_plotly(heatmap_chart(mk["transition_matrix"], theme_mode=theme, title="Empirical Transition Matrix P", zmin=0.0, zmax=1.0, fmt=".3f", height=320))
            with m2:
                st.markdown("**Regime Statistics & Stationary Distribution**")
                st.dataframe(mk["regime_stats"].round(2), use_container_width=True, hide_index=True)
