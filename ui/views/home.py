"""Home view: Multi-ticker input, configuration controls, and market data quality audit."""
from __future__ import annotations

import streamlit as st

from config.settings import (
    APPETITE_PROFILE,
    BENCHMARK_PRESETS,
    PRESET_INDIAN_BANKS,
    AnalysisConfig,
    default_start_date,
)
from ui.charts import line_comparison_chart, render_plotly
from ui.components import (
    render_disclosure,
    render_empty_state,
    render_section_header,
    render_stat_strip,
)
from ui.session_state import get_active_data, refresh_active_dataset


def render() -> None:
    cfg, fetch, cleaned = get_active_data()
    theme = st.session_state.get("theme_mode", "dark")

    render_section_header(
        "Data configuration & market universe",
        "Default core basket: Kotak Mahindra, ICICI, HDFC, and Axis Bank. Add any valid Yahoo Finance ticker.",
    )

    with st.container(border=True):
        c1, c2 = st.columns([2.2, 1])
        with c1:
            preset_options = list(PRESET_INDIAN_BANKS.keys())
            extra_existing = [t for t in cfg.tickers if t not in preset_options]
            all_selectable = preset_options + extra_existing
            selected_preset = st.multiselect(
                "Selected tickers (Yahoo Finance symbols)",
                options=all_selectable,
                default=cfg.tickers,
                format_func=lambda s: f"{s} ({PRESET_INDIAN_BANKS[s].replace(' Bank', '')})" if s in PRESET_INDIAN_BANKS else s,
            )
        with c2:
            custom_raw = st.text_input(
                "Add custom Yahoo Finance tickers",
                placeholder="e.g. JPM, RELIANCE.NS, BAC",
                help="Comma-separated Yahoo Finance symbols will be appended to your universe.",
            )

        c3, c4, c5, c6 = st.columns(4)
        with c3:
            start_dt = st.date_input("Start date", value=cfg.start_date, max_value=cfg.end_date)
        with c4:
            end_dt = st.date_input("End date", value=cfg.end_date, min_value=start_dt)
        with c5:
            freq = st.selectbox("Data frequency", ["Daily", "Weekly", "Monthly"], index=["Daily", "Weekly", "Monthly"].index(cfg.frequency))
        with c6:
            bench_opts = list(BENCHMARK_PRESETS.keys()) + (
                [cfg.benchmark_ticker] if cfg.benchmark_ticker not in BENCHMARK_PRESETS else []
            ) + ["Custom..."]
            bench_sel = st.selectbox(
                "Benchmark ticker",
                options=bench_opts,
                index=bench_opts.index(cfg.benchmark_ticker) if cfg.benchmark_ticker in bench_opts else 0,
                format_func=lambda s: f"{s} — {BENCHMARK_PRESETS[s]}" if s in BENCHMARK_PRESETS else s,
            )
            if bench_sel == "Custom...":
                bench_ticker = st.text_input("Custom benchmark symbol", value=cfg.benchmark_ticker).strip().upper() or "^NSEBANK"
            else:
                bench_ticker = bench_sel

        c7, c8, c9, c10 = st.columns(4)
        with c7:
            horizon = st.radio(
                "Investment horizon",
                [1, 5],
                index=0 if cfg.horizon_years == 1 else 1,
                format_func=lambda y: f"{y} Year{'s' if y > 1 else ''}",
                horizontal=True,
            )
        with c8:
            appetite = st.selectbox(
                "Risk appetite",
                ["Conservative", "Moderate", "Aggressive"],
                index=["Conservative", "Moderate", "Aggressive"].index(cfg.risk_appetite),
                help=str(APPETITE_PROFILE[cfg.risk_appetite]["description"]),
            )
        with c9:
            inv_amount = st.number_input("Investment amount", min_value=1000.0, value=float(cfg.investment_amount), step=50000.0, format="%.0f")
        with c10:
            rf_pct = st.number_input("Risk-free rate (% p.a.)", min_value=0.0, max_value=20.0, value=float(cfg.risk_free_rate * 100.0), step=0.25)

        b1, b2, b3 = st.columns([1.2, 1.3, 3.2])
        with b1:
            fetch_clicked = st.button("Fetch Data", type="primary", use_container_width=True)
        with b2:
            reset_clicked = st.button("Reset 4 Core Banks", use_container_width=True)
        with b3:
            st.caption(f"Active profile: {appetite} — {APPETITE_PROFILE[appetite]['description']}")

    if reset_clicked:
        st.session_state["config"] = AnalysisConfig(start_date=default_start_date(years=5))
        refresh_active_dataset(force_network=False)
        st.rerun()

    if fetch_clicked:
        extras = [t.strip().upper() for t in custom_raw.split(",") if t.strip()]
        merged = []
        for t in selected_preset + extras:
            if t and t not in merged:
                merged.append(t)
        if not merged:
            st.error("Please select or enter at least one Yahoo Finance ticker.")
        else:
            st.session_state["config"] = AnalysisConfig(
                tickers=merged,
                start_date=start_dt,
                end_date=end_dt,
                frequency=freq,  # type: ignore[arg-type]
                benchmark_ticker=bench_ticker,
                horizon_years=horizon,  # type: ignore[arg-type]
                risk_appetite=appetite,  # type: ignore[arg-type]
                investment_amount=float(inv_amount),
                risk_free_rate=float(rf_pct) / 100.0,
            )
            with st.spinner("Downloading OHLCV market data from Yahoo Finance..."):
                refresh_active_dataset(force_network=True)
            st.rerun()

    if cleaned.warnings:
        for w in cleaned.warnings:
            st.warning(w)

    if cleaned.prices.empty:
        render_empty_state(
            "No valid market series loaded",
            "Verify ticker symbols (e.g. KOTAKBANK.NS, ICICIBANK.NS, HDFCBANK.NS, AXISBANK.NS), widen the date window, and click Fetch Data.",
        )
        return

    last_updated = cleaned.common_end.strftime("%Y-%m-%d") if cleaned.common_end else "N/A"
    span_str = f"{cleaned.common_start.strftime('%Y-%m-%d')} to {last_updated}" if cleaned.common_start else "N/A"
    bench_ret_pct = (
        ((cleaned.benchmark_prices.iloc[-1] / cleaned.benchmark_prices.iloc[0]) - 1.0) * 100.0
        if len(cleaned.benchmark_prices) >= 2
        else None
    )

    render_stat_strip([
        {"label": "Valid assets loaded", "value": f"{len(fetch.valid_tickers)}/{len(cfg.tickers)}", "note": f"{cleaned.common_obs} aligned return bars", "tone": "cool"},
        {"label": "Data window", "value": cfg.frequency, "note": span_str, "tone": "cool"},
        {"label": "Benchmark return", "value": f"{bench_ret_pct:+.2f}%" if bench_ret_pct is not None else "N/A", "note": f"{fetch.benchmark_ticker} ({fetch.benchmark_name})", "tone": "ok" if (bench_ret_pct or 0) >= 0 else "bad"},
        {"label": "Cache status", "value": "Cached" if fetch.from_cache else "Live fetch", "note": f"Updated {fetch.fetched_at.strftime('%H:%M:%S')}", "tone": "accent"},
    ])

    render_section_header("Asset snapshots & data quality audit", "Verified OHLCV coverage, missing bars, and outlier checks")
    st.dataframe(cleaned.quality_report, use_container_width=True, hide_index=True)

    render_section_header("Normalized cumulative price trajectory (Base = 100)", "Aligned common trading calendar")
    norm_prices = cleaned.prices / cleaned.prices.iloc[0] * 100.0
    bench_col = f"{fetch.benchmark_ticker} (Bench)"
    if not cleaned.benchmark_prices.empty:
        b_norm = (cleaned.benchmark_prices.reindex(norm_prices.index).ffill() / cleaned.benchmark_prices.iloc[0]) * 100.0
        norm_prices[bench_col] = b_norm

    fig = line_comparison_chart(
        norm_prices,
        theme_mode=theme,
        title=f"Indexed Performance ({cfg.frequency}, Base = 100)",
        y_title="Index (Base = 100)",
        highlight_col=bench_col if bench_col in norm_prices.columns else None,
        height=430,
    )
    render_plotly(fig)

    render_disclosure(
        "All subsequent analytical modules (Portfolio Optimisation, Algorithmic Trading, Econometrics, and Decision Engine) "
        "automatically execute against this active dataset and configuration."
    )
