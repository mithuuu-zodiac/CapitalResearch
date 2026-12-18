"""Module 4 View: Algorithmic Trading Strategies, Walk-Forward Validation & GARCH(1,1)."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core.garch_model import fit_garch11
from core.trading_strategies import run_all_strategies, walk_forward_validation
from ui.charts import apply_console_layout, line_comparison_chart, render_plotly
from ui.components import render_disclosure, render_empty_state, render_section_header, render_stat_strip
from ui.session_state import get_active_data


def render() -> None:
    cfg, fetch, cleaned = get_active_data()
    theme = st.session_state.get("theme_mode", "dark")

    if cleaned.prices.empty:
        render_empty_state(
            "No price data available for algorithmic backtesting",
            "Configure tickers on Home and click Fetch Data.",
        )
        return

    render_section_header("Algorithmic trading & walk-forward backtester", "Strict causal signal execution at bar t+1 with transaction costs and slippage")

    with st.container(border=True):
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            ticker = st.selectbox("Target asset", options=list(cleaned.prices.columns))
        with c2:
            mode_label = st.radio("Position mode", ["Long-Only", "Long-Short"], horizontal=True)
            mode = "long_only" if mode_label == "Long-Only" else "long_short"
        with c3:
            cost_bps = st.number_input("Brokerage cost (bps)", min_value=0.0, max_value=100.0, value=10.0, step=2.5)
        with c4:
            slippage_bps = st.number_input("Slippage (bps)", min_value=0.0, max_value=100.0, value=5.0, step=2.5)

    with st.expander("Strategy indicator parameters", expanded=False):
        p1, p2, p3, p4, p5 = st.columns(5)
        with p1:
            sma_fast = st.number_input("SMA Fast", min_value=3, max_value=50, value=20)
        with p2:
            sma_slow = st.number_input("SMA Slow", min_value=10, max_value=200, value=50)
        with p3:
            rsi_low = st.number_input("RSI Oversold", min_value=10, max_value=45, value=30)
        with p4:
            rsi_high = st.number_input("RSI Overbought", min_value=55, max_value=90, value=70)
        with p5:
            z_entry = st.number_input("Mean-Rev Z Entry", min_value=0.5, max_value=3.5, value=1.5, step=0.25)

    close = cleaned.prices[ticker]
    vol = cleaned.volumes[ticker] if ticker in cleaned.volumes.columns else None

    bundle = run_all_strategies(
        close=close,
        volume=vol,
        mode=mode,  # type: ignore[arg-type]
        periods_per_year=cfg.periods_per_year,
        rf=cfg.risk_free_rate,
        cost_bps=float(cost_bps),
        slippage_bps=float(slippage_bps),
        sma_fast=int(sma_fast),
        sma_slow=int(sma_slow),
        rsi_low=float(rsi_low),
        rsi_high=float(rsi_high),
        z_entry=float(z_entry),
    )

    best_name = bundle["best_strategy"]
    best_res = bundle["results"][best_name]
    bh_res = bundle["results"]["Buy & Hold (Benchmark)"]

    render_stat_strip([
        {"label": "Top historical strategy", "value": best_name, "note": f"Sharpe {best_res.sharpe:.2f} vs B&H {bh_res.sharpe:.2f}", "tone": "accent"},
        {"label": "Best strategy ann. return", "value": f"{best_res.ann_return:+.2f}%", "note": f"Cumulative: {best_res.cum_return:+.2f}%", "tone": "ok" if best_res.ann_return >= bh_res.ann_return else "cool"},
        {"label": "Max drawdown", "value": f"{best_res.max_drawdown:.2f}%", "note": f"B&H Max DD: {bh_res.max_drawdown:.2f}%", "tone": "cool"},
        {"label": "Trade win rate & count", "value": f"{best_res.trade_win_rate:.1f}%", "note": f"{best_res.n_trades} signal transitions", "tone": "cool"},
    ])

    tab_bt, tab_sig, tab_wf, tab_garch = st.tabs([
        "Strategy Comparison",
        "Entry & Exit Signals",
        "Walk-Forward Validation (OOS)",
        "GARCH(1,1) Conditional Volatility",
    ])

    with tab_bt:
        st.dataframe(bundle["summary"], use_container_width=True, hide_index=True)
        eq_df = pd.DataFrame({name: res.series["Equity"] for name, res in bundle["results"].items()})
        render_plotly(
            line_comparison_chart(eq_df, theme_mode=theme, title=f"{ticker} Strategy Equity Curves (1.0 Initial)", y_title="Wealth Multiple", highlight_col=best_name, height=430)
        )

    with tab_sig:
        inspect_strat = st.selectbox("Inspect entry/exit markers for strategy", options=list(bundle["positions"].keys()), index=list(bundle["positions"].keys()).index(best_name))
        res_sel = bundle["results"][inspect_strat]
        sig_df = res_sel.signals
        ind = bundle["indicators"]

        fig = go.Figure()
        fig.add_trace(go.Scatter(x=sig_df.index, y=sig_df["Close"], mode="lines", name="Close", line=dict(color="#5DA5E8", width=1.8)))
        if inspect_strat == "SMA Crossover":
            fig.add_trace(go.Scatter(x=ind.index, y=ind["SMA_fast"], mode="lines", name=f"SMA {sma_fast}", line=dict(color="#E6A83A", width=1.2)))
            fig.add_trace(go.Scatter(x=ind.index, y=ind["SMA_slow"], mode="lines", name=f"SMA {sma_slow}", line=dict(color="#94A3B8", width=1.2)))
        elif inspect_strat == "SMA 12/26":
            fig.add_trace(go.Scatter(x=ind.index, y=ind["SMA_12"], mode="lines", name="SMA 12", line=dict(color="#E6A83A", width=1.2)))
            fig.add_trace(go.Scatter(x=ind.index, y=ind["SMA_26"], mode="lines", name="SMA 26", line=dict(color="#94A3B8", width=1.2)))

        buys = sig_df[sig_df["BuySignal"]]
        sells = sig_df[sig_df["SellSignal"]]
        fig.add_trace(go.Scatter(x=buys.index, y=buys["Close"], mode="markers", name="Entry / Long Shift", marker=dict(symbol="triangle-up", size=9, color="#4CC38A")))
        fig.add_trace(go.Scatter(x=sells.index, y=sells["Close"], mode="markers", name="Exit / Short Shift", marker=dict(symbol="triangle-down", size=9, color="#E06C65")))
        fig = apply_console_layout(fig, theme_mode=theme, title=f"{ticker} - {inspect_strat} Executed Signals", y_title="Price", height=410)
        render_plotly(fig)

        dd_comp = pd.DataFrame({
            inspect_strat: res_sel.series["Drawdown"] * 100.0,
            "Buy & Hold": bh_res.series["Drawdown"] * 100.0,
        })
        render_plotly(
            line_comparison_chart(dd_comp, theme_mode=theme, title="Strategy vs Buy & Hold Drawdown (%)", y_title="Drawdown (%)", height=330)
        )

    with tab_wf:
        n_splits = st.slider("Walk-forward OOS folds", min_value=2, max_value=6, value=4)
        wf = walk_forward_validation(
            close=close,
            volume=vol,
            mode=mode,  # type: ignore[arg-type]
            periods_per_year=cfg.periods_per_year,
            rf=cfg.risk_free_rate,
            cost_bps=float(cost_bps),
            slippage_bps=float(slippage_bps),
            n_splits=n_splits,
            sma_fast=int(sma_fast),
            sma_slow=int(sma_slow),
        )
        if wf["status"] != "ok":
            st.warning(wf["reason"])
        else:
            render_stat_strip([
                {"label": "OOS Walk-Forward Return", "value": f"{wf['oos_cum_return']:+.2f}%", "note": f"B&H OOS: {wf['bh_cum_return']:+.2f}%", "tone": "ok" if wf["oos_cum_return"] >= wf["bh_cum_return"] else "cool"},
                {"label": "OOS Sharpe Ratio", "value": f"{wf['oos_sharpe']:.3f}", "note": f"B&H OOS Sharpe: {wf['bh_sharpe']:.3f}", "tone": "cool"},
                {"label": "Avg Train Sharpe", "value": f"{wf['avg_train_sharpe']:.3f}", "note": "In-sample selection benchmark", "tone": "cool"},
                {"label": "Sharpe Decay (Train - OOS)", "value": f"{wf['sharpe_decay']:+.3f}", "note": "Lower decay indicates less overfitting", "tone": "bad" if wf["sharpe_decay"] > 0.4 else "ok"},
            ])
            st.dataframe(wf["folds"], use_container_width=True, hide_index=True)
            render_plotly(
                line_comparison_chart(wf["equity_curve"], theme_mode=theme, title="Stitched Out-of-Sample Walk-Forward Equity", y_title="Wealth Multiple", highlight_col="Walk-Forward OOS", height=380)
            )

    with tab_garch:
        g_col1, g_col2 = st.columns([1, 1])
        with g_col1:
            g_dist = st.selectbox("GARCH(1,1) error distribution", ["normal", "t", "skewt"], index=0)
        with g_col2:
            g_horizon = st.slider("Volatility forecast horizon (bars)", min_value=5, max_value=30, value=10)

        garch = fit_garch11(cleaned.simple_returns[ticker], periods_per_year=cfg.periods_per_year, dist=g_dist, forecast_horizon=g_horizon)
        if garch["status"] != "ok":
            st.warning(garch["reason"])
        else:
            render_stat_strip([
                {"label": "Latest Cond. Vol (Ann.)", "value": f"{garch['latest_cond_vol_ann']:.2f}%", "note": f"Regime: {garch['regime']} ({garch['vol_percentile']:.0f}th pct)", "tone": "accent"},
                {"label": "Volatility Persistence", "value": f"{garch['persistence']:.4f}", "note": f"alpha={garch['alpha1']:.3f}, beta={garch['beta1']:.3f}", "tone": "cool"},
                {"label": "Unconditional Vol (Ann.)", "value": f"{garch['unconditional_vol_ann']:.2f}%", "note": f"AIC={garch['aic']:.1f} | BIC={garch['bic']:.1f}", "tone": "cool"},
                {"label": "ARCH-LM / Ljung-Box Q^2 p", "value": f"{garch['lb_sq_pvalue']:.4f}", "note": "p > 0.05 means no leftover clustering", "tone": "ok" if garch["lb_sq_pvalue"] > 0.05 else "bad"},
            ])
            c_g1, c_g2 = st.columns([1.4, 1])
            with c_g1:
                render_plotly(
                    line_comparison_chart(garch["cond_vol_series"].to_frame("GARCH(1,1) Ann. Vol (%)"), theme_mode=theme, title=f"{ticker} GARCH(1,1) Conditional Volatility", y_title="Annualised Vol (%)", height=390)
                )
            with c_g2:
                st.markdown("**Estimated Parameters & Multi-Step Forecast**")
                st.dataframe(garch["params_table"].round(5), use_container_width=True, hide_index=True)
                st.dataframe(garch["forecast_vol_ann"].to_frame().round(2), use_container_width=True)

    render_disclosure(
        "Historical backtests include user-specified brokerage and slippage charges and shift every signal by one bar to eliminate look-ahead bias. "
        "Past trading performance does not guarantee future profitability."
    )
