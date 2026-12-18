"""Module 6 View: Dynamic Investment Decision Engine."""
from __future__ import annotations

import html

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core.decision_engine import DEFAULT_PILLAR_WEIGHTS, PILLAR_LABELS, normalize_weights
from ui.charts import apply_console_layout, render_plotly
from ui.components import (
    render_badge_row,
    render_disagreement_banner,
    render_disclosure,
    render_empty_state,
    render_section_header,
    render_stat_strip,
    render_verdict_chip,
)
from ui.session_state import get_active_data, get_decision_bundle


def render() -> None:
    cfg, fetch, cleaned = get_active_data()
    theme = st.session_state.get("theme_mode", "dark")

    if cleaned.prices.empty:
        render_empty_state(
            "No dataset loaded for Investment Decision Engine",
            "Go to Home, select tickers, and click Fetch Data.",
        )
        return

    render_section_header(
        "Dynamic investment decision engine",
        f"Synthesised from Modules 3, 4 & 5 | Horizon: {cfg.horizon_years}Y | Appetite: {cfg.risk_appetite}",
    )

    with st.expander("Transparent scoring weights & methodology (auto-normalised to 100%)", expanded=False):
        default_w = DEFAULT_PILLAR_WEIGHTS[cfg.risk_appetite]
        cur_w = st.session_state.get("custom_pillar_weights") or dict(default_w)

        wc1, wc2, wc3, wc4, wc5 = st.columns(5)
        with wc1:
            w_ra = st.slider(PILLAR_LABELS["risk_adjusted"], 0, 100, int(round(cur_w["risk_adjusted"] * 100)))
        with wc2:
            w_pd = st.slider(PILLAR_LABELS["portfolio_div"], 0, 100, int(round(cur_w["portfolio_div"] * 100)))
        with wc3:
            w_dg = st.slider(PILLAR_LABELS["downside_garch"], 0, 100, int(round(cur_w["downside_garch"] * 100)))
        with wc4:
            w_aw = st.slider(PILLAR_LABELS["algo_walkforward"], 0, 100, int(round(cur_w["algo_walkforward"] * 100)))
        with wc5:
            w_er = st.slider(PILLAR_LABELS["econometric_regime"], 0, 100, int(round(cur_w["econometric_regime"] * 100)))

        raw_w = {
            "risk_adjusted": w_ra / 100.0,
            "portfolio_div": w_pd / 100.0,
            "downside_garch": w_dg / 100.0,
            "algo_walkforward": w_aw / 100.0,
            "econometric_regime": w_er / 100.0,
        }
        norm_w = normalize_weights(raw_w)

        b_apply, b_reset, b_info = st.columns([1, 1, 3])
        with b_apply:
            if st.button("Apply Weights", type="primary", use_container_width=True):
                st.session_state["custom_pillar_weights"] = norm_w
                st.rerun()
        with b_reset:
            if st.button("Reset to Profile Defaults", use_container_width=True):
                st.session_state["custom_pillar_weights"] = None
                st.rerun()
        with b_info:
            st.caption(
                "Normalised active weights: "
                + ", ".join(f"{PILLAR_LABELS[k]} {norm_w[k]*100:.1f}%" for k in PILLAR_LABELS)
            )

        st.markdown(
            """
            **Scoring & Alignment Rules:**
            - `Aligned`: All analytical pillars are broadly consistent and Risk Score <= Risk Appetite Cap.
            - `Models Disagree`: Analytical lenses diverge significantly across return, downside, algo, or econometric signals.
            - `Risk Cap Exceeded`: Risk Score exceeds the selected Risk Appetite threshold.
            - `INSUFFICIENT DATA`: Returned whenever available return observations fall below the frequency minimum.
            - Composite scores and risk scores are non-directive quantitative research indicators only.
            """
        )

    with st.spinner("Running integrated Portfolio, Walk-Forward Algo, GARCH & Econometric synthesis..."):
        bundle = get_decision_bundle(st.session_state.get("custom_pillar_weights"))

    decisions = bundle["decisions"]
    summary_df = bundle["summary_table"]

    if bundle["status"] == "insufficient_data":
        st.error("INSUFFICIENT DATA: Sample length is below minimum statistical requirements.")
        st.dataframe(summary_df, use_container_width=True, hide_index=True)
        return

    aligned_count = sum(1 for d in decisions if d.classification == "Aligned")
    disagree_count = sum(1 for d in decisions if d.disagreement_flag)
    top_d = decisions[0]
    total_alloc = sum(d.suggested_weight_pct for d in decisions)

    render_stat_strip([
        {"label": "Highest model score", "value": f"{top_d.ticker} ({top_d.overall_score:.1f})", "note": f"Status: {top_d.classification}", "tone": "ok" if top_d.classification == "Aligned" else "accent"},
        {"label": "Aligned assets", "value": f"{aligned_count} / {len(decisions)}", "note": f"Within {cfg.risk_appetite} risk cap & aligned", "tone": "cool"},
        {"label": "Model disagreements", "value": str(disagree_count), "note": "Surfaced explicitly when lenses diverge", "tone": "accent" if disagree_count else "ok"},
        {"label": "Suggested allocation sum", "value": f"{total_alloc:.1f}%", "note": f"Capital: {cfg.investment_amount:,.0f}", "tone": "cool"},
    ])

    st.dataframe(summary_df, use_container_width=True, hide_index=True)

    c1, c2 = st.columns([1.15, 1])
    with c1:
        fig_stack = go.Figure()
        tickers_ordered = [d.ticker for d in decisions]
        p_colors = {
            "risk_adjusted": "#5DA5E8",
            "portfolio_div": "#4CC38A",
            "downside_garch": "#E6A83A",
            "algo_walkforward": "#A78BFA",
            "econometric_regime": "#94A3B8",
        }
        for pk, label in PILLAR_LABELS.items():
            fig_stack.add_trace(
                go.Bar(
                    y=tickers_ordered,
                    x=[d.pillar_contributions.get(pk, 0.0) for d in decisions],
                    name=label,
                    orientation="h",
                    marker=dict(color=p_colors[pk]),
                )
            )
        fig_stack = apply_console_layout(
            fig_stack,
            theme_mode=theme,
            title="Weighted Pillar Contributions (0–100)",
            x_title="Score Points (0–100)",
            height=max(340, 56 * len(decisions) + 120),
        )
        fig_stack.update_layout(
            barmode="stack",
            hovermode="y unified",
            xaxis=dict(range=[0, 100]),
            margin=dict(l=52, r=24, t=48, b=95),
            legend=dict(orientation="h", yanchor="top", y=-0.26, xanchor="left", x=0.0),
        )
        fig_stack.update_yaxes(autorange="reversed")
        render_plotly(fig_stack)

    with c2:
        fig_scat = go.Figure()
        risk_vals = [float(d.risk_score) for d in decisions if d.risk_score is not None]
        score_vals = [float(d.overall_score) for d in decisions if d.overall_score is not None]
        x_min = max(0.0, min(risk_vals) - 12.0) if risk_vals else 0.0
        x_max = min(100.0, max(risk_vals) + 12.0) if risk_vals else 100.0
        y_min = max(0.0, min(score_vals) - 6.0) if score_vals else 0.0
        y_max = min(100.0, max(score_vals) + 8.0) if score_vals else 100.0

        for d in decisions:
            col = ("#4CC38A" if (d.overall_score or 0) >= 60 else "#5DA5E8") if d.classification == "Aligned" else "#E6A83A"
            fig_scat.add_trace(
                go.Scatter(
                    x=[d.risk_score],
                    y=[d.overall_score],
                    mode="markers+text",
                    name=d.ticker,
                    text=[d.ticker],
                    textposition="top center",
                    textfont=dict(size=11),
                    marker=dict(size=max(12, d.suggested_weight_pct * 0.55), color=col, line=dict(width=1, color="#FFFFFF")),
                )
            )
        fig_scat = apply_console_layout(
            fig_scat,
            theme_mode=theme,
            title="Composite Score vs Risk Score (size = weight)",
            x_title="Risk Score (0 Safest -> 100 Riskiest)",
            y_title="Overall Score (0–100)",
            height=max(340, 56 * len(decisions) + 120),
            show_legend=False,
        )
        fig_scat.update_layout(
            hovermode="closest",
            xaxis=dict(range=[x_min, x_max]),
            yaxis=dict(range=[y_min, y_max]),
        )
        render_plotly(fig_scat)

    render_section_header("Per-asset institutional evidence dossiers", "Exact findings, drivers, invalidation risks & sensitivity across risk appetites")

    for d in decisions:
        header_line = f"{d.ticker} — {d.company_name} | Score: {d.overall_score:.1f} | Risk: {d.risk_score:.1f} | Weight: {d.suggested_weight_pct:.1f}% | {d.classification}"
        with st.expander(header_line, expanded=(d == decisions[0])):
            render_badge_row([
                render_verdict_chip(d.classification),
                f'<span class="console-chip console-chip--instrument">Return: {html.escape(d.return_potential)}</span>',
                f'<span class="console-chip">Role: {html.escape(d.portfolio_suitability)}</span>',
                f'<span class="console-chip">Horizon: {html.escape(d.horizon_suitability)}</span>',
            ])
            if d.disagreement_flag:
                render_disagreement_banner(d.disagreement_summary)

            d1, d2 = st.columns([1.15, 1])
            with d1:
                st.markdown("**1. What the models found**")
                for item in d.what_models_found:
                    st.markdown(f"- {item}")

                st.markdown("**2. Metrics that influenced the score**")
                for inf in d.influencing_metrics:
                    st.markdown(f"- {inf}")

                st.markdown("**3. Why the stock received this score**")
                st.write(d.score_explanation)

                st.markdown("**4. Risks that could invalidate this assessment**")
                for rsk in d.invalidation_risks:
                    st.markdown(f"- {rsk}")

            with d2:
                st.markdown("**5. Sensitivity across risk appetites**")
                sens_compact = d.appetite_sensitivity.rename(columns={
                    "Risk Appetite": "Appetite",
                    "Overall Score": "Score",
                    "Risk Score": "Risk",
                    "Suggested Weight (%)": "Weight %",
                    "Allocation Amount": "Amount",
                })
                st.dataframe(sens_compact, use_container_width=True, hide_index=True)

                st.markdown("**Pillar Breakdown (0–100)**")
                p_df = pd.DataFrame([
                    {
                        "Pillar": PILLAR_LABELS[k],
                        "Score": round(d.pillar_scores[k], 1),
                        "Weight %": round(bundle["weights_used"][k] * 100, 1),
                        "Pts": round(d.pillar_contributions[k], 1),
                    }
                    for k in PILLAR_LABELS
                ])
                st.dataframe(p_df, use_container_width=True, hide_index=True)

    render_disclosure(
        "Analytical Disclosure: All scores, allocations, and model alignment statuses are derived strictly from historical backtests, "
        "sample covariance, GARCH(1,1) conditional volatility, and econometric regressions. These are non-directive quantitative indicators; historical backtested performance is distinct from future expected returns "
        "and is never a guarantee of future results."
    )
