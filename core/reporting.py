"""Excel (.xlsx) and PDF (.pdf) institutional report generators."""
from __future__ import annotations

import io
from datetime import datetime
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from core.data_cleaning import CleanedDataset
from core.excel_exporter import build_excel_context, generate_three_sheet_excel


def export_excel_report(bundle: dict[str, Any]) -> bytes:
    """
    Build the institutional 3-worksheet Excel workbook from live model outputs.
    Delegates to `core.excel_exporter` so all Excel structure & charts live in one module.
    """
    cfg = bundle["config"]
    cleaned: CleanedDataset | None = bundle.get("cleaned")
    if cleaned is None:
        prices: pd.DataFrame = bundle.get("prices", pd.DataFrame())
        rets = prices.pct_change().dropna() if not prices.empty else pd.DataFrame()
        log_ret = np.log(prices / prices.shift(1)).dropna() if not prices.empty else pd.DataFrame()
        cleaned = CleanedDataset(
            prices=prices,
            volumes=bundle.get("volumes", pd.DataFrame(index=prices.index, columns=prices.columns, data=0.0)),
            simple_returns=rets,
            log_returns=log_ret,
            benchmark_prices=pd.Series(dtype=float),
            benchmark_returns=pd.Series(dtype=float),
            quality_report=bundle.get("quality_df", pd.DataFrame()),
            common_start=prices.index[0] if not prices.empty else None,
            common_end=prices.index[-1] if not prices.empty else None,
            common_obs=len(rets),
            sufficient_portfolio=len(rets) >= cfg.min_observations,
            warnings=[],
        )

    dec_bundle = bundle.get("dec_bundle") or {
        "status": "ok" if bundle.get("decisions") else "insufficient_data",
        "decisions": bundle.get("decisions", []),
        "summary_table": bundle.get("decisions_df", pd.DataFrame()),
    }
    ctx = build_excel_context(
        cfg=cfg,
        cleaned=cleaned,
        dec_bundle=dec_bundle,
        params=bundle.get("params"),
    )
    return generate_three_sheet_excel(ctx)


def _chart_normalized_prices(prices: pd.DataFrame) -> io.BytesIO:
    fig, ax = plt.subplots(figsize=(7.2, 2.9), dpi=160)
    norm = prices / prices.iloc[0] * 100.0
    palette = ["#E8A838", "#5FA8E8", "#52C48D", "#E06C75", "#B3B9C5", "#9B8CE8"]
    for i, col in enumerate(norm.columns):
        ax.plot(norm.index, norm[col], label=col, linewidth=1.6, color=palette[i % len(palette)])
    ax.set_title("Normalized Historical Performance (Base = 100)", fontsize=10, fontweight="bold", pad=8)
    ax.set_ylabel("Index Level", fontsize=8)
    ax.grid(alpha=0.25, linewidth=0.6)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="upper left", fontsize=7, frameon=False, ncol=3)
    ax.tick_params(labelsize=7)
    fig.tight_layout()
    out = io.BytesIO()
    fig.savefig(out, format="png")
    plt.close(fig)
    out.seek(0)
    return out


def _chart_decision_scores(decisions_df: pd.DataFrame) -> io.BytesIO:
    fig, ax = plt.subplots(figsize=(7.2, 2.7), dpi=160)
    valid = decisions_df.dropna(subset=["Overall Score"]).copy()
    if valid.empty:
        ax.text(0.5, 0.5, "Insufficient data for decision score chart", ha="center", va="center")
    else:
        y = np.arange(len(valid))
        bar_colors = []
        status_col = "Model Status" if "Model Status" in valid.columns else "Verdict"
        for _, row in valid.iterrows():
            st_val = str(row.get(status_col, ""))
            sc_val = float(row.get("Overall Score", 50.0))
            if st_val == "Aligned":
                bar_colors.append("#49A878" if sc_val >= 60.0 else "#5DA5E8")
            else:
                bar_colors.append("#E8A838")
        ax.barh(y, valid["Overall Score"], height=0.55, color=bar_colors)
        ax.set_yticks(y)
        ax.set_yticklabels(valid["Ticker"], fontsize=8)
        ax.invert_yaxis()
        ax.set_xlim(0, 100)
        ax.axvline(50, color="#64748B", linestyle="--", linewidth=0.9, label="Midpoint (50)")
        ax.set_xlabel("Composite Model Score (0 - 100)", fontsize=8)
        ax.set_title("Dynamic Decision Engine Composite Scores", fontsize=10, fontweight="bold", pad=8)
        ax.legend(fontsize=7, frameon=False, loc="lower right")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="x", alpha=0.25, linewidth=0.6)
    ax.tick_params(labelsize=7)
    fig.tight_layout()
    out = io.BytesIO()
    fig.savefig(out, format="png")
    plt.close(fig)
    out.seek(0)
    return out


def _df_to_rl_table(df: pd.DataFrame, max_cols: int = 8) -> Table:
    sub = df.iloc[:, :max_cols].copy()
    if sub.index.name or not isinstance(sub.index, pd.RangeIndex):
        sub = sub.reset_index()
    sub = sub.iloc[:, :max_cols]
    data = [list(sub.columns)]
    for _, row in sub.iterrows():
        formatted = []
        for val in row:
            if isinstance(val, float):
                formatted.append(f"{val:.2f}" if np.isfinite(val) else "—")
            else:
                formatted.append(str(val)[:26])
        data.append(formatted)

    t = Table(data, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1C2430")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#F8FAFC")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


def export_pdf_report(bundle: dict[str, Any]) -> bytes:
    """Generate a structured multi-page institutional PDF research report."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=1.5 * cm, bottomMargin=1.5 * cm)
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=16, spaceAfter=6, textColor=colors.HexColor("#0F172A"))
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=11.5, spaceBefore=10, spaceAfter=4, textColor=colors.HexColor("#1E293B"))
    body = ParagraphStyle("Body", parent=styles["Normal"], fontSize=8.8, leading=12.5, textColor=colors.HexColor("#334155"))
    note = ParagraphStyle("Note", parent=styles["Normal"], fontSize=7.8, leading=11, textColor=colors.HexColor("#475569"))

    cfg = bundle["config"]
    story: list[Any] = [
        Paragraph("Banking & Investment Analytics — Institutional Research Report", h1),
        Paragraph(
            f"Generated {datetime.now().strftime('%Y-%m-%d %H:%M')} | Tickers: {', '.join(cfg.tickers)} | "
            f"Window: {cfg.start_date} to {cfg.end_date} ({cfg.frequency}) | "
            f"Horizon: {cfg.horizon_years}Y | Risk Appetite: {cfg.risk_appetite} | Benchmark: {cfg.benchmark_ticker}",
            note,
        ),
        Spacer(1, 8),
        Paragraph("1. Investment Decision Engine Summary", h2),
        Paragraph(
            "Composite scores, risk metrics, model alignment statuses, and suggested weights below are quantitative research outputs synthesised exclusively from Portfolio Optimisation, Walk-Forward Algorithmic Backtesting, "
            "GARCH(1,1) Conditional Volatility, and ARDL/VAR/Markov Econometric models under the selected risk appetite.",
            body,
        ),
        Spacer(1, 4),
    ]

    decisions_df = bundle.get("decisions_df", pd.DataFrame())
    if not decisions_df.empty:
        status_col = "Model Status" if "Model Status" in decisions_df.columns else "Verdict"
        story.append(_df_to_rl_table(decisions_df[["Ticker", "Company", "Overall Score", "Risk Score", status_col, "Suggested Weight (%)", "Models Disagree"]]))
        story.append(Spacer(1, 8))
        story.append(Image(_chart_decision_scores(decisions_df), width=17.5 * cm, height=6.5 * cm))

    prices = bundle.get("prices", pd.DataFrame())
    if not prices.empty:
        story.append(Spacer(1, 6))
        story.append(Image(_chart_normalized_prices(prices), width=17.5 * cm, height=7.0 * cm))

    story.append(PageBreak())
    story.append(Paragraph("2. Exploratory Asset Metrics & Data Quality", h2))
    exp_df = bundle.get("exploratory_df", pd.DataFrame())
    if not exp_df.empty:
        story.append(_df_to_rl_table(exp_df, max_cols=7))
        story.append(Spacer(1, 8))

    story.append(Paragraph("3. Portfolio Optimisation Comparison", h2))
    port_df = bundle.get("portfolio_comp_df", pd.DataFrame())
    if not port_df.empty:
        story.append(_df_to_rl_table(port_df, max_cols=8))
        story.append(Spacer(1, 8))

    story.append(Paragraph("4. Algorithmic Strategy Backtest Leaderboard", h2))
    algo_df = bundle.get("algo_summary_df", pd.DataFrame())
    if not algo_df.empty:
        story.append(_df_to_rl_table(algo_df, max_cols=8))
        story.append(Spacer(1, 8))

    story.append(Paragraph("5. Evidence & Risk Disclosure", h2))
    for d in bundle.get("decisions", [])[:6]:
        story.append(Paragraph(f"<b>{d.ticker} ({d.company_name}) — {d.classification}</b> (Score: {d.overall_score}, Risk: {d.risk_score})", body))
        story.append(Paragraph(f"Why: {d.score_explanation}", note))
        if d.invalidation_risks:
            story.append(Paragraph(f"Key risks: {' '.join(d.invalidation_risks[:2])}", note))
        story.append(Spacer(1, 4))

    story.append(Spacer(1, 8))
    story.append(Paragraph(
        "<b>Important Disclosure:</b> All metrics, backtests, GARCH estimates, econometric tests, model alignment statuses, and decision scores reflect historical market data and statistical assumptions. "
        "These quantitative outputs are non-directive analytical indicators; backtested performance is not a guarantee of future returns, and statistical association or Granger precedence does not prove structural causation.",
        note,
    ))

    doc.build(story)
    return buf.getvalue()
