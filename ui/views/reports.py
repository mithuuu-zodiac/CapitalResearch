"""Reports & Saved Snapshots View: Excel (.xlsx), PDF (.pdf), and SQLite persistence."""
from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st

from core.garch_model import fit_garch11
from core.portfolio_optimization import (
    compare_portfolios,
    equal_weight_portfolio,
    exploratory_metrics,
    max_return_constrained_portfolio,
    max_sharpe_portfolio,
    mean_reversion_portfolio,
    min_variance_portfolio,
)
from core.reporting import export_excel_report, export_pdf_report
from core.storage import delete_analysis, list_analyses, load_analysis, save_analysis
from core.trading_strategies import run_all_strategies
from ui.components import render_disclosure, render_empty_state, render_section_header
from ui.session_state import get_active_data, get_decision_bundle


def _assemble_report_bundle() -> dict:
    cfg, fetch, cleaned = get_active_data()
    rets = cleaned.simple_returns
    ppy = cfg.periods_per_year
    rf = cfg.risk_free_rate

    dec_bundle = get_decision_bundle(st.session_state.get("custom_pillar_weights"))
    exp_df = exploratory_metrics(rets, rf=rf, periods_per_year=ppy, benchmark_returns=cleaned.benchmark_returns) if not rets.empty else pd.DataFrame()

    if not rets.empty and len(rets.columns) >= 2:
        ports = [
            min_variance_portfolio(rets, rf=rf, periods_per_year=ppy),
            max_sharpe_portfolio(rets, rf=rf, periods_per_year=ppy),
            max_return_constrained_portfolio(rets, rf=rf, periods_per_year=ppy),
            equal_weight_portfolio(rets, rf=rf, periods_per_year=ppy),
            mean_reversion_portfolio(cleaned.prices, rets, rf=rf, periods_per_year=ppy),
        ]
        port_comp_df, _, _ = compare_portfolios(ports, risk_appetite=cfg.risk_appetite)
        weights_df = pd.DataFrame({p.name: p.weights * 100.0 for p in ports}).T.round(2)
    else:
        port_comp_df = pd.DataFrame()
        weights_df = pd.DataFrame()

    algo_rows = []
    garch_rows = []
    for t in cleaned.prices.columns:
        vol_s = cleaned.volumes[t] if t in cleaned.volumes.columns else None
        ab = run_all_strategies(cleaned.prices[t], vol_s, periods_per_year=ppy, rf=rf)
        sub = ab["summary"].copy()
        sub.insert(0, "Ticker", t)
        algo_rows.append(sub)

        g = fit_garch11(rets[t], periods_per_year=ppy)
        if g.get("status") == "ok":
            garch_rows.append({
                "Ticker": t,
                "Latest Cond. Vol (%)": round(g["latest_cond_vol_ann"], 2),
                "Unconditional Vol (%)": round(g["unconditional_vol_ann"], 2),
                "Alpha[1]": round(g["alpha1"], 4),
                "Beta[1]": round(g["beta1"], 4),
                "Persistence": round(g["persistence"], 4),
                "Regime": g["regime"],
                "AIC": round(g["aic"], 1),
            })

    sens_frames = []
    for d in dec_bundle.get("decisions", []):
        if not d.appetite_sensitivity.empty:
            sf = d.appetite_sensitivity.copy()
            sf.insert(0, "Ticker", d.ticker)
            sens_frames.append(sf)

    return {
        "config": cfg,
        "prices": cleaned.prices,
        "quality_df": cleaned.quality_report,
        "exploratory_df": exp_df,
        "portfolio_comp_df": port_comp_df,
        "weights_df": weights_df,
        "algo_summary_df": pd.concat(algo_rows, ignore_index=True) if algo_rows else pd.DataFrame(),
        "garch_summary_df": pd.DataFrame(garch_rows),
        "decisions": dec_bundle.get("decisions", []),
        "decisions_df": dec_bundle.get("summary_table", pd.DataFrame()),
        "sensitivity_df": pd.concat(sens_frames, ignore_index=True) if sens_frames else pd.DataFrame(),
    }


def render() -> None:
    cfg, fetch, cleaned = get_active_data()
    if cleaned.prices.empty:
        render_empty_state(
            "No active dataset to export",
            "Fetch market data on the Home page before generating Excel or PDF reports.",
        )
        return

    render_section_header("Institutional research exports", "Download live Excel workbooks and PDF reports generated directly from active models", icon_key="report")

    if st.button("Build Latest Excel & PDF Reports", type="primary"):
        with st.spinner("Compiling workbook and institutional PDF charts..."):
            bundle = _assemble_report_bundle()
            st.session_state["export_xlsx"] = export_excel_report(bundle)
            st.session_state["export_pdf"] = export_pdf_report(bundle)
            st.session_state["export_ts"] = datetime.now().strftime("%Y%m%d_%H%M%S")
            st.session_state["export_bundle"] = bundle

    if "export_xlsx" in st.session_state and "export_pdf" in st.session_state:
        ts = st.session_state["export_ts"]
        c1, c2 = st.columns(2)
        with c1:
            st.download_button(
                "Download Excel Workbook (.xlsx)",
                data=st.session_state["export_xlsx"],
                file_name=f"banking_investment_analytics_{ts}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )
        with c2:
            st.download_button(
                "Download PDF Research Report (.pdf)",
                data=st.session_state["export_pdf"],
                file_name=f"banking_investment_report_{ts}.pdf",
                mime="application/pdf",
                use_container_width=True,
            )

    render_section_header("Saved research snapshots (SQLite)", "Persist configurations and decision outcomes locally for auditability", icon_key="terminal")
    s1, s2 = st.columns([2.5, 1])
    with s1:
        snap_label = st.text_input("Snapshot label", value=f"{cfg.risk_appetite} {cfg.horizon_years}Y ({len(cfg.tickers)} tickers)")
    with s2:
        st.write("")
        if st.button("Save Snapshot to SQLite", use_container_width=True):
            dec_bundle = get_decision_bundle(st.session_state.get("custom_pillar_weights"))
            row_id = save_analysis(
                label=snap_label,
                config_dict=cfg.to_dict(),
                summary_df=dec_bundle["summary_table"],
                decisions=dec_bundle["decisions"],
            )
            st.success(f"Saved snapshot #{row_id} to local SQLite archive.")

    saved_df = list_analyses()
    if saved_df.empty:
        st.info("No saved snapshots yet.")
    else:
        st.dataframe(saved_df, use_container_width=True, hide_index=True)
        a1, a2, a3 = st.columns([1.2, 1, 1])
        with a1:
            sel_id = st.selectbox("Select snapshot ID", options=saved_df["ID"].tolist())
        with a2:
            st.write("")
            if st.button("Inspect Snapshot", use_container_width=True):
                loaded = load_analysis(int(sel_id))
                if loaded:
                    st.session_state["loaded_snapshot"] = loaded
        with a3:
            st.write("")
            if st.button("Delete Snapshot", use_container_width=True):
                delete_analysis(int(sel_id))
                st.session_state.pop("loaded_snapshot", None)
                st.rerun()

        if "loaded_snapshot" in st.session_state:
            snap = st.session_state["loaded_snapshot"]
            st.markdown(f"**Snapshot #{snap['id']}: {snap['label']} ({snap['created_at']})**")
            st.dataframe(snap["summary_df"], use_container_width=True, hide_index=True)

    render_disclosure("All exported tables and PDF plots are rendered dynamically from the currently active dataset and configuration.")
