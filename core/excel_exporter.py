"""Institutional 3-worksheet Excel workbook generator using openpyxl."""
from __future__ import annotations

import io
import math
from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import (
    BarChart,
    LineChart,
    PieChart,
    RadarChart,
    Reference,
    ScatterChart,
    Series,
)
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from config.settings import APPETITE_PROFILE, AnalysisConfig
from core.data_cleaning import CleanedDataset
from core.decision_engine import DEFAULT_PILLAR_WEIGHTS, PILLAR_LABELS
from core.econometrics import (
    adf_stationarity_table,
    fit_ardl_uecm,
    fit_koyck_dlm,
    fit_restricted_almon_dlm,
    fit_unrestricted_dlm,
    fit_var_analysis,
    johansen_and_vecm,
)
from core.feature_engineering import compute_drawdowns
from core.garch_model import fit_garch11
from core.portfolio_optimization import (
    compare_portfolios,
    compute_efficient_frontier,
    equal_weight_portfolio,
    exploratory_metrics,
    goal_programming_allocation,
    max_return_constrained_portfolio,
    max_sharpe_portfolio,
    mean_reversion_portfolio,
    min_variance_portfolio,
    portfolio_risk_report,
)
from core.trading_strategies import run_all_strategies, walk_forward_validation

SHEET_OVERVIEW = "Investment Overview"
SHEET_PORT_TRADE = "Portfolio & Trading"
SHEET_ECON_DEC = "Econometrics & Decision"

# Institutional Palette
C_NAVY_DARK = "111827"
C_SLATE_NAV = "1E293B"
C_SLATE_HDR = "334155"
C_AMBER_ACC = "D97706"
C_ZEBRA = "F8FAFC"
C_WHITE = "FFFFFF"
C_TOTAL_BG = "EFF6FF"
C_NOTE_BG = "F1F5F9"
C_BORDER = "CBD5E1"
C_INK = "0F172A"
C_MUTED = "475569"

C_GREEN_BG = "DCFCE7"
C_GREEN_FG = "166534"
C_AMBER_BG = "FEF3C7"
C_AMBER_FG = "92400E"
C_RED_BG = "FEE2E2"
C_RED_FG = "991B1B"

CHART_PALETTE = ["2563EB", "D97706", "059669", "DC2626", "7C3AED", "0891B2", "475569", "CA8A04"]

THIN_SIDE = Side(style="thin", color=C_BORDER)
MED_AMBER = Side(style="medium", color=C_AMBER_ACC)
DOUBLE_BOT = Side(style="double", color=C_SLATE_HDR)
CELL_BORDER = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)
TOTAL_BORDER = Border(top=THIN_SIDE, bottom=DOUBLE_BOT, left=THIN_SIDE, right=THIN_SIDE)
SECTION_BORDER = Border(bottom=MED_AMBER)

FONT_TITLE = Font(name="Calibri", size=14, bold=True, color=C_WHITE)
FONT_SUBTITLE = Font(name="Calibri", size=9.5, italic=True, color="CBD5E1")
FONT_NAV = Font(name="Calibri", size=9.5, bold=True, color="F8FAFC", underline="single")
FONT_SECTION = Font(name="Calibri", size=11, bold=True, color=C_WHITE)
FONT_SUBSEC = Font(name="Calibri", size=10, bold=True, color=C_SLATE_NAV)
FONT_TH = Font(name="Calibri", size=9.5, bold=True, color=C_WHITE)
FONT_DATA = Font(name="Calibri", size=9.5, color=C_INK)
FONT_TOTAL = Font(name="Calibri", size=9.5, bold=True, color=C_INK)
FONT_NOTE = Font(name="Calibri", size=9, color=C_MUTED)

FILL_TITLE = PatternFill("solid", fgColor=C_NAVY_DARK)
FILL_NAV = PatternFill("solid", fgColor=C_SLATE_NAV)
FILL_SECTION = PatternFill("solid", fgColor=C_SLATE_NAV)
FILL_SUBSEC = PatternFill("solid", fgColor="E2E8F0")
FILL_TH = PatternFill("solid", fgColor=C_SLATE_HDR)
FILL_ZEBRA = PatternFill("solid", fgColor=C_ZEBRA)
FILL_WHITE = PatternFill("solid", fgColor=C_WHITE)
FILL_TOTAL = PatternFill("solid", fgColor=C_TOTAL_BG)
FILL_NOTE = PatternFill("solid", fgColor=C_NOTE_BG)


def _safe_val(val: Any) -> Any:
    """Convert non-finite numbers and pandas scalars into openpyxl-safe primitives."""
    if val is None:
        return None
    if isinstance(val, (bool, np.bool_)):
        return bool(val)
    if isinstance(val, (int, np.integer)):
        return int(val)
    if isinstance(val, (float, np.floating)):
        f = float(val)
        return f if math.isfinite(f) else None
    if isinstance(val, pd.Timestamp):
        return val.strftime("%Y-%m-%d")
    if isinstance(val, str):
        return val
    return str(val)


def _downsample_df(df: pd.DataFrame, max_points: int = 95) -> pd.DataFrame:
    """Downsample time series while preserving start, end, and clean chronology."""
    if df is None or df.empty or len(df) <= max_points:
        return df.copy() if df is not None else pd.DataFrame()
    idx = np.linspace(0, len(df) - 1, max_points, dtype=int)
    return df.iloc[idx].copy()


def _sheet_banner(ws, title: str, subtitle: str, max_col: int = 15) -> int:
    """Render standardized institutional header + inter-sheet navigation bar, freezing at A5."""
    end_ltr = get_column_letter(max_col)
    ws.merge_cells(f"A1:{end_ltr}1")
    ws["A1"] = title
    ws["A1"].font = FONT_TITLE
    ws["A1"].fill = FILL_TITLE
    ws["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 28

    ws.merge_cells(f"A2:{end_ltr}2")
    ws["A2"] = subtitle
    ws["A2"].font = FONT_SUBTITLE
    ws["A2"].fill = FILL_TITLE
    ws["A2"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[2].height = 18

    # Row 3: Navigation hyperlinks bar
    nav_links = [
        ("A3", "B3", "Go to: Investment Overview", f"#'{SHEET_OVERVIEW}'!A1"),
        ("C3", "D3", "Go to: Portfolio & Trading", f"#'{SHEET_PORT_TRADE}'!A1"),
        ("E3", "F3", "Go to: Econometrics & Decision", f"#'{SHEET_ECON_DEC}'!A1"),
    ]
    for c in range(1, max_col + 1):
        cell = ws.cell(row=3, column=c)
        cell.fill = FILL_NAV
    for c1, c2, lbl, target in nav_links:
        ws.merge_cells(f"{c1}:{c2}")
        cell = ws[c1]
        cell.value = lbl
        cell.hyperlink = target
        cell.font = FONT_NAV
        cell.fill = FILL_NAV
        cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[3].height = 22
    ws.row_dimensions[4].height = 10
    ws.freeze_panes = "A5"
    ws.views.sheetView[0].showGridLines = True
    return 5


def _section_header(ws, row: int, title: str, max_col: int = 15, right_note: str = "") -> int:
    end_ltr = get_column_letter(max_col)
    if right_note and max_col >= 10:
        mid_ltr = get_column_letter(max_col - 4)
        nxt_ltr = get_column_letter(max_col - 3)
        ws.merge_cells(f"A{row}:{mid_ltr}{row}")
        ws.merge_cells(f"{nxt_ltr}{row}:{end_ltr}{row}")
        ws[f"{nxt_ltr}{row}"] = right_note
        ws[f"{nxt_ltr}{row}"].font = FONT_SUBTITLE
        ws[f"{nxt_ltr}{row}"].fill = FILL_SECTION
        ws[f"{nxt_ltr}{row}"].alignment = Alignment(horizontal="right", vertical="center", indent=1)
    else:
        ws.merge_cells(f"A{row}:{end_ltr}{row}")

    ws[f"A{row}"] = title
    ws[f"A{row}"].font = FONT_SECTION
    ws[f"A{row}"].fill = FILL_SECTION
    ws[f"A{row}"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    for col in range(1, max_col + 1):
        ws.cell(row=row, column=col).border = SECTION_BORDER
        ws.cell(row=row, column=col).fill = FILL_SECTION
    ws.row_dimensions[row].height = 24
    return row + 1


def _sub_header(ws, row: int, title: str, max_col: int = 15) -> int:
    end_ltr = get_column_letter(max_col)
    ws.merge_cells(f"A{row}:{end_ltr}{row}")
    cell = ws[f"A{row}"]
    cell.value = title
    cell.font = FONT_SUBSEC
    cell.fill = FILL_SUBSEC
    cell.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[row].height = 20
    return row + 1


def _write_table(
    ws,
    start_row: int,
    headers: list[str],
    rows: list[list[Any]],
    formats: dict[int, str] | None = None,
    start_col: int = 1,
    total_row: list[Any] | None = None,
    enable_filter: bool = False,
) -> tuple[int, int, int]:
    """Write formatted table with headers, zebra rows, optional formula total row.
    Returns (next_row, header_row, last_data_row).
    """
    formats = formats or {}
    hdr_row = start_row
    for offset, h in enumerate(headers):
        c = ws.cell(row=hdr_row, column=start_col + offset, value=h)
        c.font = FONT_TH
        c.fill = FILL_TH
        c.border = CELL_BORDER
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[hdr_row].height = 24

    cur = hdr_row + 1
    first_data = cur
    for r_idx, row_vals in enumerate(rows):
        fill = FILL_ZEBRA if r_idx % 2 == 1 else FILL_WHITE
        for offset, val in enumerate(row_vals):
            c = ws.cell(row=cur, column=start_col + offset, value=_safe_val(val) if not (isinstance(val, str) and val.startswith("=")) else val)
            c.font = FONT_DATA
            c.fill = fill
            c.border = CELL_BORDER
            fmt = formats.get(offset)
            if fmt:
                c.number_format = fmt
            if isinstance(val, (int, float, np.integer, np.floating)) or (isinstance(val, str) and val.startswith("=")) or fmt:
                c.alignment = Alignment(horizontal="right", vertical="center")
            else:
                c.alignment = Alignment(horizontal="left", vertical="center", wrap_text=len(str(val or "")) > 34)
        max_lines = max((max(1, len(str(v or "")) // 48 + 1) for v in row_vals if isinstance(v, str) and not v.startswith("=")), default=1)
        ws.row_dimensions[cur].height = max(19, min(52, 16 * max_lines))
        cur += 1

    last_data = max(first_data, cur - 1)

    if total_row is not None:
        for offset, val in enumerate(total_row):
            c = ws.cell(row=cur, column=start_col + offset, value=val)
            c.font = FONT_TOTAL
            c.fill = FILL_TOTAL
            c.border = TOTAL_BORDER
            fmt = formats.get(offset)
            if fmt and offset > 0:
                c.number_format = fmt
            c.alignment = Alignment(horizontal="left" if offset == 0 else "right", vertical="center")
        ws.row_dimensions[cur].height = 21
        cur += 1

    if enable_filter and rows:
        end_c = get_column_letter(start_col + len(headers) - 1)
        start_c = get_column_letter(start_col)
        ws.auto_filter.ref = f"{start_c}{hdr_row}:{end_c}{last_data}"

    return cur + 1, hdr_row, last_data


def _style_chart_series(chart, idx: int) -> None:
    if idx < len(chart.series):
        s = chart.series[idx]
        col = CHART_PALETTE[idx % len(CHART_PALETTE)]
        s.graphicalProperties.line.solidFill = col
        s.graphicalProperties.line.width = 22000


def _apply_status_cf(ws, cell_range: str) -> None:
    ws.conditional_formatting.add(
        cell_range,
        CellIsRule(operator="equal", formula=['"Aligned"'], fill=PatternFill("solid", fgColor=C_GREEN_BG), font=Font(bold=True, color=C_GREEN_FG)),
    )
    ws.conditional_formatting.add(
        cell_range,
        CellIsRule(operator="equal", formula=['"Models Disagree"'], fill=PatternFill("solid", fgColor=C_AMBER_BG), font=Font(bold=True, color=C_AMBER_FG)),
    )
    ws.conditional_formatting.add(
        cell_range,
        CellIsRule(operator="equal", formula=['"Risk Cap Exceeded"'], fill=PatternFill("solid", fgColor=C_AMBER_BG), font=Font(bold=True, color=C_AMBER_FG)),
    )
    ws.conditional_formatting.add(
        cell_range,
        CellIsRule(operator="equal", formula=['"INSUFFICIENT DATA"'], fill=PatternFill("solid", fgColor=C_RED_BG), font=Font(bold=True, color=C_RED_FG)),
    )


def _apply_pos_neg_cf(ws, cell_range: str) -> None:
    ws.conditional_formatting.add(
        cell_range,
        CellIsRule(operator="greaterThan", formula=["0"], font=Font(color=C_GREEN_FG)),
    )
    ws.conditional_formatting.add(
        cell_range,
        CellIsRule(operator="lessThan", formula=["0"], font=Font(color=C_RED_FG)),
    )


def _finalize_column_widths(ws, max_col: int, custom_widths: dict[int, float] | None = None) -> None:
    custom_widths = custom_widths or {}
    for col_idx in range(1, max_col + 1):
        if col_idx in custom_widths:
            ws.column_dimensions[get_column_letter(col_idx)].width = custom_widths[col_idx]
            continue
        max_len = 11
        for row in ws.iter_rows(min_row=5, max_row=ws.max_row, min_col=col_idx, max_col=col_idx):
            cell = row[0]
            # Skip merged banner/narrative text when computing column width
            if cell.coordinate in ws.merged_cells:
                continue
            val = cell.value
            if val is None or (isinstance(val, str) and val.startswith("=")):
                continue
            max_len = max(max_len, len(str(val)))
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max(max_len + 3, 13), 26)


def build_excel_context(
    cfg: AnalysisConfig,
    cleaned: CleanedDataset,
    dec_bundle: dict[str, Any],
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run and assemble all real model outputs across Modules 3, 4, 5, and 6 for Excel export."""
    params = params or {}
    rets = cleaned.simple_returns
    prices = cleaned.prices
    ppy = cfg.periods_per_year
    rf = cfg.risk_free_rate
    tickers = list(prices.columns)

    # 1. Exploratory Metrics
    exp_df = exploratory_metrics(rets, rf=rf, periods_per_year=ppy, benchmark_returns=cleaned.benchmark_returns) if not rets.empty else pd.DataFrame()

    # 2. Portfolio Optimisation (Module 3)
    p_params = params.get("portfolio", {})
    max_w_cap = float(p_params.get("max_weight_pct", float(APPETITE_PROFILE[cfg.risk_appetite]["max_single_weight"]) * 100.0)) / 100.0
    target_vol_cap = float(p_params.get("target_vol_pct", float(APPETITE_PROFILE[cfg.risk_appetite]["target_vol_cap"]) * 100.0)) / 100.0

    port_allocs: list[Any] = []
    port_risk_map: dict[str, dict[str, Any]] = {}
    ef_df = pd.DataFrame()
    gp_res: dict[str, Any] = {}
    preferred_port = "N/A"
    port_rationale = "Portfolio optimisation requires at least 2 valid tickers."

    if not rets.empty and len(tickers) >= 2:
        p_mv = min_variance_portfolio(rets, rf=rf, periods_per_year=ppy, max_weight=max_w_cap)
        p_ms = max_sharpe_portfolio(rets, rf=rf, periods_per_year=ppy, max_weight=max_w_cap)
        p_mr_c = max_return_constrained_portfolio(rets, target_ann_vol=target_vol_cap, rf=rf, periods_per_year=ppy, max_weight=max_w_cap)
        p_eq = equal_weight_portfolio(rets, rf=rf, periods_per_year=ppy)
        p_mrev = mean_reversion_portfolio(prices, rets, rf=rf, periods_per_year=ppy, max_weight=max_w_cap)
        gp_res = goal_programming_allocation(
            rets,
            rf=rf,
            periods_per_year=ppy,
            target_ann_return=float(p_params.get("gp_target_ret_pct", 16.0)) / 100.0,
            max_ann_vol=float(p_params.get("gp_max_vol_pct", 22.0)) / 100.0,
            max_single_weight=float(p_params.get("gp_max_weight_pct", 40.0)) / 100.0,
            max_period_cvar95=float(p_params.get("gp_max_cvar_pct", 3.5)) / 100.0,
            risk_appetite=cfg.risk_appetite,
        )
        port_allocs = [p_mv, p_ms, p_mr_c, p_eq, p_mrev, gp_res["allocation"]]
        _, preferred_port, port_rationale = compare_portfolios(port_allocs, risk_appetite=cfg.risk_appetite)
        for p in port_allocs:
            port_risk_map[p.name] = portfolio_risk_report(rets, p.weights, rf=rf, periods_per_year=ppy)
        ef_df = compute_efficient_frontier(rets, rf=rf, periods_per_year=ppy, n_points=25, max_weight=max_w_cap)

    # 3. Algorithmic Trading & GARCH (Module 4)
    t_params = params.get("trading", {})
    primary_ticker = str(t_params.get("ticker", tickers[0] if tickers else ""))
    if primary_ticker not in tickers and tickers:
        primary_ticker = tickers[0]
    t_mode = str(t_params.get("mode", "long_only"))
    cost_bps = float(t_params.get("cost_bps", 10.0))
    slip_bps = float(t_params.get("slippage_bps", 5.0))
    sma_fast = int(t_params.get("sma_fast", 20))
    sma_slow = int(t_params.get("sma_slow", 50))

    primary_algo: dict[str, Any] = {}
    primary_wf: dict[str, Any] = {}
    cross_stock_algo: list[dict[str, Any]] = []
    garch_by_ticker: dict[str, dict[str, Any]] = {}

    for t in tickers:
        vol_s = cleaned.volumes[t] if t in cleaned.volumes.columns else None
        ab = run_all_strategies(
            prices[t],
            vol_s,
            mode=t_mode,  # type: ignore[arg-type]
            periods_per_year=ppy,
            rf=rf,
            cost_bps=cost_bps,
            slippage_bps=slip_bps,
            sma_fast=sma_fast,
            sma_slow=sma_slow,
        )
        best_s = ab["best_strategy"]
        b_res = ab["results"][best_s]
        bh_res = ab["results"]["Buy & Hold (Benchmark)"]
        cross_stock_algo.append({
            "Ticker": t,
            "Best Strategy": best_s,
            "Sharpe": b_res.sharpe,
            "Ann Return": b_res.ann_return / 100.0,
            "Max Drawdown": b_res.max_drawdown / 100.0,
            "Win Rate": b_res.trade_win_rate / 100.0,
            "Trades": b_res.n_trades,
            "B&H Return": bh_res.ann_return / 100.0,
            "B&H Sharpe": bh_res.sharpe,
        })
        if t == primary_ticker:
            primary_algo = ab
            primary_wf = walk_forward_validation(
                prices[t],
                vol_s,
                mode=t_mode,  # type: ignore[arg-type]
                periods_per_year=ppy,
                rf=rf,
                cost_bps=cost_bps,
                slippage_bps=slip_bps,
                n_splits=4,
                sma_fast=sma_fast,
                sma_slow=sma_slow,
            )

        if t in rets.columns:
            garch_by_ticker[t] = fit_garch11(rets[t], periods_per_year=ppy, dist=str(t_params.get("garch_dist", "normal")))

    # 4. Econometrics (Module 5)
    e_params = params.get("econometrics", {})
    econ_bundle: dict[str, Any] = {"status": "insufficient_data"}
    if not rets.empty:
        rets_e = rets.copy()
        log_p = np.log(prices.copy())
        if not cleaned.benchmark_returns.empty:
            b_ret = cleaned.benchmark_returns.reindex(rets_e.index).dropna()
            b_px = cleaned.benchmark_prices.reindex(log_p.index).ffill().dropna()
            if len(b_ret) == len(rets_e) and len(b_px) == len(log_p):
                rets_e["Benchmark"] = b_ret
                log_p["Benchmark"] = np.log(b_px)

        all_ecols = list(rets_e.columns)
        dep_var = str(e_params.get("dep_var", tickers[0])) if tickers else ""
        if dep_var not in rets.columns and tickers:
            dep_var = tickers[0]
        indep_cands = [c for c in all_ecols if c != dep_var]
        default_indep = indep_cands[-1] if "Benchmark" in indep_cands else (indep_cands[0] if indep_cands else dep_var)
        indep_var = str(e_params.get("indep_var", default_indep))
        if indep_var not in indep_cands and indep_cands:
            indep_var = default_indep
        max_lags = int(e_params.get("max_lags", 4))
        ic_choice = str(e_params.get("ic", "aic"))

        adf_df = adf_stationarity_table(log_p)
        u_dlm = fit_unrestricted_dlm(rets_e[dep_var], rets_e[indep_var], max_lags=max_lags) if indep_var != dep_var else {"status": "na"}
        r_dlm = fit_restricted_almon_dlm(rets_e[dep_var], rets_e[indep_var], max_lags=max_lags, poly_degree=2) if indep_var != dep_var else {"status": "na"}
        k_dlm = fit_koyck_dlm(rets_e[dep_var], rets_e[indep_var]) if indep_var != dep_var else {"status": "na"}
        exog_cols = [c for c in all_ecols if c != dep_var][:3]
        ardl_res = fit_ardl_uecm(log_p[dep_var], log_p[exog_cols], maxlag=min(max_lags, 4), maxorder=min(max_lags, 3), ic="aic" if ic_choice != "bic" else "bic") if exog_cols else {"status": "na"}
        var_res = fit_var_analysis(rets, maxlags=max_lags, ic=ic_choice, irf_horizon=10) if len(tickers) >= 2 else {"status": "na"}
        vecm_res = johansen_and_vecm(np.log(prices), det_order=0, k_ar_diff=max(1, min(max_lags - 1, 3))) if len(tickers) >= 2 else {"status": "na"}

        econ_bundle = {
            "status": "ok",
            "dep_var": dep_var,
            "indep_var": indep_var,
            "max_lags": max_lags,
            "ic": ic_choice,
            "adf_df": adf_df,
            "u_dlm": u_dlm,
            "r_dlm": r_dlm,
            "k_dlm": k_dlm,
            "ardl": ardl_res,
            "var": var_res,
            "vecm": vecm_res,
        }

    return {
        "config": cfg,
        "cleaned": cleaned,
        "exploratory_df": exp_df,
        "port_allocs": port_allocs,
        "port_risk_map": port_risk_map,
        "preferred_port": preferred_port,
        "port_rationale": port_rationale,
        "ef_df": ef_df,
        "gp_res": gp_res,
        "primary_ticker": primary_ticker,
        "primary_algo": primary_algo,
        "primary_wf": primary_wf,
        "cross_stock_algo": cross_stock_algo,
        "garch_by_ticker": garch_by_ticker,
        "econ": econ_bundle,
        "dec_bundle": dec_bundle,
        "trading_costs": (cost_bps, slip_bps, t_mode, sma_fast, sma_slow),
    }


def _build_sheet_overview(wb: Workbook, ctx: dict[str, Any]) -> None:
    ws = wb.create_sheet(title=SHEET_OVERVIEW)
    cfg: AnalysisConfig = ctx["config"]
    cleaned: CleanedDataset = ctx["cleaned"]
    exp_df: pd.DataFrame = ctx["exploratory_df"]
    qual_df: pd.DataFrame = cleaned.quality_report.set_index("Ticker") if not cleaned.quality_report.empty else pd.DataFrame()
    decisions = ctx["dec_bundle"].get("decisions", [])
    dec_map = {d.ticker: d for d in decisions}
    port_allocs = ctx["port_allocs"]

    cur = _sheet_banner(
        ws,
        "BANKING & INVESTMENT ANALYTICS — EXECUTIVE INVESTMENT OVERVIEW",
        f"Generated {datetime.now().strftime('%Y-%m-%d %H:%M')} | Universe: {', '.join(cfg.tickers)} | Window: {cfg.start_date} to {cfg.end_date} ({cfg.frequency}) | Benchmark: {cfg.benchmark_ticker}",
        max_col=15,
    )

    # Configuration & Capital Anchor Block
    cur = _section_header(ws, cur, "1. ANALYSIS CONFIGURATION & PARAMETERS", max_col=15, right_note="All downstream allocations link dynamically to Capital ($C$7)")
    cfg_rows = [
        ["Selected Tickers", ", ".join(cfg.tickers), "Investment Capital", cfg.investment_amount, "Risk Appetite", cfg.risk_appetite],
        ["Analysis Period", f"{cfg.start_date} to {cfg.end_date}", "Data Frequency", cfg.frequency, "Investment Horizon", f"{cfg.horizon_years} Year(s)"],
        ["Benchmark Ticker", cfg.benchmark_ticker, "Risk-Free Rate", cfg.risk_free_rate, "Aligned Return Bars", cleaned.common_obs],
    ]
    # Capital cell sits at D7 (Row 7, Col 4) -> wait let's inspect exact row!
    # cur is row 6 (header row = 6, first data row = 7 -> D7 is Investment Capital!)
    cap_row = cur + 1
    cap_cell_ref = f"$D${cap_row}"
    cur, _, _ = _write_table(
        ws,
        cur,
        ["Parameter", "Value", "Parameter ", "Value ", "Parameter  ", "Value  "],
        cfg_rows,
        formats={3: "#,##0.00"},
    )
    # Fix format on Row cap_row+2 Col 4 (Risk-Free Rate)
    ws.cell(row=cap_row + 2, column=4).number_format = "0.00%"

    # Executive Summary Table
    cur = _section_header(ws, cur, "2. EXECUTIVE ASSET & DECISION SUMMARY", max_col=15, right_note="Live Excel formulas compute Capital Allocation & Averages")
    exec_headers = [
        "Ticker",
        "Company",
        "Latest Price",
        "Historical Return",
        "Annualised Return",
        "Annualised Vol",
        "Sharpe Ratio",
        "Sortino Ratio",
        "Max Drawdown",
        "VaR (95%)",
        "CVaR (95%)",
        "Overall Score",
        "Model Status",
        "Suggested Weight",
        "Suggested Capital",
    ]
    exec_rows: list[list[Any]] = []
    tickers = list(cleaned.prices.columns) if not cleaned.prices.empty else [d.ticker for d in decisions]
    first_exec_row = cur + 1

    for idx, t in enumerate(tickers):
        r_num = first_exec_row + idx
        d = dec_map.get(t)
        q = qual_df.loc[t] if t in qual_df.index else {}
        e = exp_df.loc[t] if t in exp_df.index else {}

        latest_px = q.get("Latest Price", np.nan) if len(qual_df) else np.nan
        hist_ret = (float(e.get("Cumulative Return (%)", np.nan)) / 100.0) if len(exp_df) else np.nan
        ann_ret = (float(e.get("Annualised Return (%)", np.nan)) / 100.0) if len(exp_df) else np.nan
        ann_vol = (float(e.get("Annualised Volatility (%)", np.nan)) / 100.0) if len(exp_df) else np.nan
        sharpe = float(e.get("Sharpe Ratio", np.nan)) if len(exp_df) else np.nan
        sortino = float(e.get("Sortino Ratio", np.nan)) if len(exp_df) else np.nan
        mdd = (float(e.get("Max Drawdown (%)", np.nan)) / 100.0) if len(exp_df) else np.nan
        var95 = (float(e.get("Hist. VaR 95% (%)", np.nan)) / 100.0) if len(exp_df) else np.nan
        cvar95 = (float(e.get("Hist. CVaR 95% (%)", np.nan)) / 100.0) if len(exp_df) else np.nan

        score_val = float(d.overall_score) if (d and d.overall_score is not None) else None
        verdict = d.classification if d else "INSUFFICIENT DATA"
        sug_w = (float(d.suggested_weight_pct) / 100.0) if d else 0.0
        comp = d.company_name if d else str(q.get("Company", t))

        exec_rows.append([
            t,
            comp,
            latest_px,
            hist_ret,
            ann_ret,
            ann_vol,
            sharpe,
            sortino,
            mdd,
            var95,
            cvar95,
            score_val,
            verdict,
            sug_w,
            f"=N{r_num}*{cap_cell_ref}",
        ])

    last_exec_row = first_exec_row + max(len(exec_rows) - 1, 0)
    exec_total = [
        "Portfolio / Average",
        f"{len(exec_rows)} Assets",
        "",
        f"=AVERAGE(D{first_exec_row}:D{last_exec_row})",
        f"=AVERAGE(E{first_exec_row}:E{last_exec_row})",
        f"=AVERAGE(F{first_exec_row}:F{last_exec_row})",
        f"=AVERAGE(G{first_exec_row}:G{last_exec_row})",
        f"=AVERAGE(H{first_exec_row}:H{last_exec_row})",
        f"=MIN(I{first_exec_row}:I{last_exec_row})",
        f"=AVERAGE(J{first_exec_row}:J{last_exec_row})",
        f"=AVERAGE(K{first_exec_row}:K{last_exec_row})",
        f"=AVERAGE(L{first_exec_row}:L{last_exec_row})",
        f'=COUNTIF(M{first_exec_row}:M{last_exec_row},"Aligned")&" Aligned"',
        f"=SUM(N{first_exec_row}:N{last_exec_row})",
        f"=SUM(O{first_exec_row}:O{last_exec_row})",
    ] if exec_rows else None

    exec_fmts = {
        2: "#,##0.00",
        3: "0.00%",
        4: "0.00%",
        5: "0.00%",
        6: "0.000",
        7: "0.000",
        8: "0.00%",
        9: "0.00%",
        10: "0.00%",
        11: "0.0",
        13: "0.0%",
        14: "#,##0",
    }
    cur, exec_hdr_row, exec_last_data = _write_table(
        ws, cur, exec_headers, exec_rows, formats=exec_fmts, total_row=exec_total, enable_filter=True
    )
    if exec_rows:
        _apply_status_cf(ws, f"M{first_exec_row}:M{exec_last_data}")
        _apply_pos_neg_cf(ws, f"D{first_exec_row}:E{exec_last_data}")

    # Dynamic Executive Summary Narrative
    cur = _section_header(ws, cur, "3. DYNAMIC INVESTMENT SUMMARY & KEY RISKS", max_col=15)
    valid_decs = [d for d in decisions if d.overall_score is not None]
    if valid_decs:
        strongest = valid_decs[0]
        weakest = valid_decs[-1]
        disagreements = [d.ticker for d in valid_decs if d.disagreement_flag]
        dis_text = f"Model disagreements detected on: {', '.join(disagreements)}. " if disagreements else "All quantitative lenses are broadly aligned across assets. "
        summary_lines = [
            f"Strongest Performer: {strongest.ticker} ({strongest.company_name}) leads with composite score {strongest.overall_score:.1f}/100 ({strongest.classification}), Risk Score {strongest.risk_score:.1f}/100, and suggested weight {strongest.suggested_weight_pct:.1f}%. {strongest.what_models_found[0] if strongest.what_models_found else ''}",
            f"Weakest Performer: {weakest.ticker} ({weakest.company_name}) ranks lowest at {weakest.overall_score:.1f}/100 ({weakest.classification}), Risk Score {weakest.risk_score:.1f}/100, with suggested allocation {weakest.suggested_weight_pct:.1f}%. Key risk: {weakest.invalidation_risks[0] if weakest.invalidation_risks else 'Elevated volatility relative to peers.'}",
            f"Portfolio Strategy ({cfg.risk_appetite}): {ctx['port_rationale']} {dis_text}Disclosure: Quantitative research metrics only; historical backtests and econometric estimates do not guarantee future performance.",
        ]
    else:
        summary_lines = ["Insufficient market observations to generate a composite investment summary."]

    for line in summary_lines:
        ws.merge_cells(f"A{cur}:O{cur}")
        c = ws[f"A{cur}"]
        c.value = line
        c.font = FONT_DATA
        c.fill = FILL_NOTE
        c.border = CELL_BORDER
        c.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        ws.row_dimensions[cur].height = 30
        cur += 1
    cur += 1

    # Portfolio Strategy Comparison Bridge Table (links directly to Sheet 2 via formulas!)
    cur = _section_header(ws, cur, "4. PORTFOLIO STRATEGY COMPARISON (CROSS-SHEET LINKED TO PORTFOLIO & TRADING)", max_col=15)
    port_comp_headers = ["Strategy", "Expected Ann. Return", "Annualised Volatility", "Sharpe Ratio", "Sortino Ratio", "Max Drawdown", "VaR (95%)", "CVaR (95%)"]
    # Sheet 2 Table A1 starts at Row 6 (hdr=6, first data=7)
    s2_first_port_row = 7
    bridge_rows: list[list[Any]] = []
    for idx, p in enumerate(port_allocs):
        sr = s2_first_port_row + idx
        bridge_rows.append([
            f"='{SHEET_PORT_TRADE}'!A{sr}",
            f"='{SHEET_PORT_TRADE}'!B{sr}",
            f"='{SHEET_PORT_TRADE}'!C{sr}",
            f"='{SHEET_PORT_TRADE}'!D{sr}",
            f"='{SHEET_PORT_TRADE}'!E{sr}",
            f"='{SHEET_PORT_TRADE}'!F{sr}",
            f"='{SHEET_PORT_TRADE}'!G{sr}",
            f"='{SHEET_PORT_TRADE}'!H{sr}",
        ])
    port_hdr_row = cur
    port_first_data = cur + 1
    port_last_data = cur + len(bridge_rows)
    if bridge_rows:
        cur, port_hdr_row, port_last_data = _write_table(
            ws,
            cur,
            port_comp_headers,
            bridge_rows,
            formats={1: "0.00%", 2: "0.00%", 3: "0.000", 4: "0.000", 5: "0.00%", 6: "0.00%", 7: "0.00%"},
        )
    else:
        cur, _, _ = _write_table(ws, cur, ["Status"], [["Portfolio optimisation requires at least 2 valid tickers."]])

    # Reserve dedicated chart bands BEFORE writing Bottom Historical Appendix
    cur = _section_header(ws, cur, "5. EXECUTIVE VISUAL ANALYTICS (5 EMBEDDED CHARTS)", max_col=15)
    chart1_anchor_row = cur
    cur += 19
    chart2_anchor_row = cur
    cur += 19
    chart3_anchor_row = cur
    cur += 19

    # Methodology & Data Sources
    cur = _section_header(ws, cur, "6. DATA SOURCES & METHODOLOGY NOTES", max_col=15)
    notes = [
        ["Data Source", "Yahoo Finance adjusted OHLCV via yfinance; calendar-aligned across selected universe with missing-bar and 5-sigma anomaly audit."],
        ["Portfolio Models", "Markowitz Min-Variance, Max-Sharpe, Vol-Constrained Max Return, Equal Weight, Mean Reversion (AR(1)/Z-Score), and Weighted Goal Programming."],
        ["Trading & Volatility", "7 technical strategies executed strictly at bar t+1 (no look-ahead) with brokerage & slippage costs, Walk-Forward OOS validation, and GARCH(1,1)."],
        ["Econometrics & Decision", "ADF, DLM (Unrestricted/Almon/Koyck), ARDL/UECM Bounds Test, VAR/IRF/FEVD, Johansen/VECM, and dynamic 5-pillar Decision Engine."],
    ]
    cur, _, _ = _write_table(ws, cur, ["Domain", "Methodology & Governance"], notes)

    # Bottom Appendix: Normalized Cumulative Returns (Base = 100) for Chart 1
    cur = _section_header(ws, cur, "APPENDIX: HISTORICAL CUMULATIVE RETURNS INDEX (BASE = 100)", max_col=15)
    if not cleaned.prices.empty:
        norm_df = cleaned.prices / cleaned.prices.iloc[0] * 100.0
        if not cleaned.benchmark_prices.empty:
            norm_df[f"{cfg.benchmark_ticker} (Bench)"] = (
                cleaned.benchmark_prices.reindex(norm_df.index).ffill() / cleaned.benchmark_prices.iloc[0]
            ) * 100.0
        norm_ds = _downsample_df(norm_df, max_points=90)
        app_headers = ["Date"] + list(norm_ds.columns)
        app_rows = [[idx.strftime("%Y-%m-%d")] + [round(float(v), 2) for v in row] for idx, row in norm_ds.iterrows()]
        app_fmts = {i: "#,##0.00" for i in range(1, len(app_headers))}
        cur, app_hdr_row, app_last_row = _write_table(ws, cur, app_headers, app_rows, formats=app_fmts)

        # Chart 1: Historical Cumulative Returns Comparison (A{chart1_anchor_row})
        c1 = LineChart()
        c1.title = "Historical Cumulative Returns Comparison (Base = 100)"
        c1.style = 2
        c1.y_axis.title = "Indexed Level (Base = 100)"
        c1.x_axis.title = "Date"
        c1.width = 15.6
        c1.height = 8.6
        data_ref = Reference(ws, min_col=2, max_col=len(app_headers), min_row=app_hdr_row, max_row=app_last_row)
        cats_ref = Reference(ws, min_col=1, min_row=app_hdr_row + 1, max_row=app_last_row)
        c1.add_data(data_ref, titles_from_data=True)
        c1.set_categories(cats_ref)
        for i in range(len(app_headers) - 1):
            _style_chart_series(c1, i)
        ws.add_chart(c1, f"A{chart1_anchor_row}")

    # Chart 2: Risk vs Return Scatter Plot (I{chart1_anchor_row})
    if exec_rows:
        c2 = ScatterChart()
        c2.title = "Risk vs Return Scatter Plot (Annualised)"
        c2.style = 2
        c2.x_axis.title = "Annualised Volatility"
        c2.y_axis.title = "Annualised Return"
        c2.x_axis.number_format = "0.0%"
        c2.y_axis.number_format = "0.0%"
        c2.width = 15.6
        c2.height = 8.6
        for idx, t in enumerate(tickers):
            r = first_exec_row + idx
            x_ref = Reference(ws, min_col=6, min_row=r, max_row=r)
            y_ref = Reference(ws, min_col=5, min_row=r, max_row=r)
            s = Series(y_ref, xvalues=x_ref, title=t)
            s.marker.symbol = "circle"
            s.marker.size = 9
            s.graphicalProperties.line.noFill = True
            s.marker.graphicalProperties.solidFill = CHART_PALETTE[idx % len(CHART_PALETTE)]
            c2.series.append(s)
        ws.add_chart(c2, f"I{chart1_anchor_row}")

        # Chart 3: Investment Score Comparison (A{chart2_anchor_row})
        c3 = BarChart()
        c3.type = "col"
        c3.title = "Overall Investment Score Comparison (0-100)"
        c3.style = 2
        c3.y_axis.title = "Score (0-100)"
        c3.y_axis.scaling.min = 0
        c3.y_axis.scaling.max = 100
        c3.width = 15.6
        c3.height = 8.6
        c3_data = Reference(ws, min_col=12, min_row=exec_hdr_row, max_row=exec_last_data)
        c3_cats = Reference(ws, min_col=1, min_row=first_exec_row, max_row=exec_last_data)
        c3.add_data(c3_data, titles_from_data=True)
        c3.set_categories(c3_cats)
        c3.legend = None
        if c3.series:
            c3.series[0].graphicalProperties.solidFill = CHART_PALETTE[0]
        ws.add_chart(c3, f"A{chart2_anchor_row}")

        # Chart 4: Recommended Portfolio Allocation (I{chart2_anchor_row})
        c4 = PieChart()
        c4.title = f"Recommended Portfolio Allocation ({cfg.risk_appetite})"
        c4.style = 2
        c4.width = 15.6
        c4.height = 8.6
        c4_data = Reference(ws, min_col=14, min_row=exec_hdr_row, max_row=exec_last_data)
        c4_cats = Reference(ws, min_col=1, min_row=first_exec_row, max_row=exec_last_data)
        c4.add_data(c4_data, titles_from_data=True)
        c4.set_categories(c4_cats)
        ws.add_chart(c4, f"I{chart2_anchor_row}")

    # Chart 5: Portfolio Strategy Comparison (A{chart3_anchor_row})
    if bridge_rows:
        c5 = BarChart()
        c5.type = "col"
        c5.grouping = "clustered"
        c5.title = "Portfolio Strategy Comparison (Return vs Volatility)"
        c5.style = 2
        c5.y_axis.title = "Annualised Rate"
        c5.y_axis.number_format = "0.0%"
        c5.width = 24.0
        c5.height = 8.6
        c5_data = Reference(ws, min_col=2, max_col=3, min_row=port_hdr_row, max_row=port_last_data)
        c5_cats = Reference(ws, min_col=1, min_row=port_first_data, max_row=port_last_data)
        c5.add_data(c5_data, titles_from_data=True)
        c5.set_categories(c5_cats)
        for i in range(2):
            if i < len(c5.series):
                c5.series[i].graphicalProperties.solidFill = CHART_PALETTE[i]
        ws.add_chart(c5, f"A{chart3_anchor_row}")

    _finalize_column_widths(ws, 15, {1: 16, 2: 26, 13: 22, 15: 17})


def _build_sheet_portfolio_trading(wb: Workbook, ctx: dict[str, Any]) -> None:
    ws = wb.create_sheet(title=SHEET_PORT_TRADE)
    cfg: AnalysisConfig = ctx["config"]
    cleaned: CleanedDataset = ctx["cleaned"]
    port_allocs = ctx["port_allocs"]
    port_risk_map = ctx["port_risk_map"]
    tickers = list(cleaned.prices.columns) if not cleaned.prices.empty else []

    cur = _sheet_banner(
        ws,
        "PORTFOLIO OPTIMISATION, ALGORITHMIC TRADING & GARCH VOLATILITY",
        f"Universe: {', '.join(cfg.tickers)} | Risk Appetite: {cfg.risk_appetite} | Primary Trading Asset: {ctx['primary_ticker']}",
        max_col=15,
    )

    # ===== SECTION A: PORTFOLIO OPTIMISATION =====
    cur = _section_header(ws, cur, "SECTION A — PORTFOLIO OPTIMISATION & RISK DECOMPOSITION", max_col=15, right_note=f"Preferred: {ctx['preferred_port']}")
    p_headers = [
        "Strategy",
        "Exp. Ann. Return",
        "Ann. Volatility",
        "Sharpe Ratio",
        "Sortino Ratio",
        "Max Drawdown",
        "VaR (95%)",
        "CVaR (95%)",
        "HHI Concentration",
        "Effective N",
        "Div. Ratio",
    ]
    p_rows: list[list[Any]] = []
    p_first_row = cur + 1
    for p in port_allocs:
        smry = port_risk_map.get(p.name, {}).get("summary", {})
        p_rows.append([
            p.name,
            p.ann_return,
            p.ann_vol,
            p.sharpe,
            p.sortino,
            p.max_drawdown,
            p.var_95,
            p.cvar_95,
            smry.get("HHI Concentration"),
            smry.get("Effective N Assets"),
            smry.get("Diversification Ratio"),
        ])
    p_last_row = p_first_row + max(len(p_rows) - 1, 0)
    p_total = [
        "Best / Extremum",
        f"=MAX(B{p_first_row}:B{p_last_row})",
        f"=MIN(C{p_first_row}:C{p_last_row})",
        f"=MAX(D{p_first_row}:D{p_last_row})",
        f"=MAX(E{p_first_row}:E{p_last_row})",
        f"=MAX(F{p_first_row}:F{p_last_row})",
        f"=MAX(G{p_first_row}:G{p_last_row})",
        f"=MAX(H{p_first_row}:H{p_last_row})",
        f"=MIN(I{p_first_row}:I{p_last_row})",
        f"=MAX(J{p_first_row}:J{p_last_row})",
        f"=MAX(K{p_first_row}:K{p_last_row})",
    ] if p_rows else None

    if p_rows:
        cur, p_hdr_row, p_last_data = _write_table(
            ws,
            cur,
            p_headers,
            p_rows,
            formats={1: "0.00%", 2: "0.00%", 3: "0.000", 4: "0.000", 5: "0.00%", 6: "0.00%", 7: "0.00%", 8: "0.000", 9: "0.00", 10: "0.00"},
            total_row=p_total,
            enable_filter=True,
        )
    else:
        cur, p_hdr_row, p_last_data = _write_table(ws, cur, ["Status"], [["At least 2 valid tickers are required for portfolio optimisation."]])

    # Table A2: Individual Stock Weights Matrix (%)
    cur = _sub_header(ws, cur, "Table A2 — Individual Stock Weights Across Optimised Strategies", max_col=15)
    w_hdr_row = cur
    w_first_row = cur + 1
    w_last_row = cur
    if port_allocs and tickers:
        w_headers = ["Ticker"] + [p.name for p in port_allocs]
        w_rows = []
        for t in tickers:
            w_rows.append([t] + [float(p.weights.get(t, 0.0)) for p in port_allocs])
        w_last_row = w_first_row + len(w_rows) - 1
        w_total = ["Total Allocation"] + [f"=SUM({get_column_letter(2+i)}{w_first_row}:{get_column_letter(2+i)}{w_last_row})" for i in range(len(port_allocs))]
        w_fmts = {i: "0.00%" for i in range(1, len(w_headers))}
        cur, w_hdr_row, w_last_row = _write_table(ws, cur, w_headers, w_rows, formats=w_fmts, total_row=w_total)

    # Table A3: Goal Programming Audit & Euler Risk Decomposition (Max Sharpe)
    if ctx["gp_res"] and "goal_audit" in ctx["gp_res"]:
        cur = _sub_header(ws, cur, "Table A3 — Goal Programming Attainment Audit", max_col=15)
        ga_df = ctx["gp_res"]["goal_audit"]
        cur, _, _ = _write_table(ws, cur, list(ga_df.columns), ga_df.values.tolist())

    if "Maximum Sharpe Ratio" in port_risk_map:
        cur = _sub_header(ws, cur, "Table A4 — Individual Stock Risk Contribution (Maximum Sharpe Portfolio)", max_col=15)
        rc_df = port_risk_map["Maximum Sharpe Ratio"]["contributions"]
        rc_rows = []
        for _, r in rc_df.iterrows():
            rc_rows.append([
                r["Asset"],
                float(r["Weight (%)"]) / 100.0,
                float(r["Standalone Vol (%)"]) / 100.0,
                float(r["Marginal Risk Contrib (%)"]) / 100.0,
                float(r["Component Risk Contrib (%)"]) / 100.0,
                float(r["Risk Share (%)"]) / 100.0,
            ])
        rc_first = cur + 1
        rc_last = rc_first + len(rc_rows) - 1
        rc_total = ["Portfolio Total", f"=SUM(B{rc_first}:B{rc_last})", "", "", f"=SUM(E{rc_first}:E{rc_last})", f"=SUM(F{rc_first}:F{rc_last})"]
        cur, _, _ = _write_table(
            ws, cur, ["Asset", "Weight", "Standalone Vol", "Marginal RC", "Component RC", "Risk Share"], rc_rows,
            formats={1: "0.00%", 2: "0.00%", 3: "0.00%", 4: "0.00%", 5: "0.00%"}, total_row=rc_total
        )

    # Reserve Chart Band for Section A (3 charts: 2 rows of bands)
    secA_chart_r1 = cur
    cur += 19
    secA_chart_r2 = cur
    cur += 19

    # ===== SECTION B: ALGORITHMIC TRADING =====
    cost_bps, slip_bps, t_mode, sma_fast, sma_slow = ctx["trading_costs"]
    cur = _section_header(
        ws, cur, f"SECTION B — ALGORITHMIC TRADING BACKTESTS ({ctx['primary_ticker']})", max_col=15,
        right_note=f"Mode: {t_mode} | Brokerage: {cost_bps:.0f} bps | Slippage: {slip_bps:.0f} bps",
    )
    algo = ctx["primary_algo"]
    t_hdr_row = cur
    t_first_row = cur + 1
    t_last_row = cur
    if algo and "summary" in algo:
        sum_df: pd.DataFrame = algo["summary"]
        t_headers = [
            "Strategy",
            "Mode",
            "Trades",
            "Win Rate",
            "Cumulative Return",
            "Annualised Return",
            "Annualised Vol",
            "Max Drawdown",
            "Sharpe Ratio",
            "Sortino Ratio",
            "Cost Drag",
            "Time in Market",
        ]
        t_rows = []
        for _, r in sum_df.iterrows():
            t_rows.append([
                r["Strategy"],
                r["Mode"],
                int(r["Trades"]),
                float(r["Trade Win Rate (%)"]) / 100.0,
                float(r["Cumulative Return (%)"]) / 100.0,
                float(r["Annualised Return (%)"]) / 100.0,
                float(r["Annualised Vol (%)"]) / 100.0,
                float(r["Max Drawdown (%)"]) / 100.0,
                float(r["Sharpe Ratio"]),
                float(r["Sortino Ratio"]),
                float(r["Cost Drag (%)"]) / 100.0,
                float(r["Time in Market (%)"]) / 100.0,
            ])
        t_last_row = t_first_row + len(t_rows) - 1
        t_total = [
            "Best Strategy Summary",
            "",
            f"=AVERAGE(C{t_first_row}:C{t_last_row})",
            f"=MAX(D{t_first_row}:D{t_last_row})",
            f"=MAX(E{t_first_row}:E{t_last_row})",
            f"=MAX(F{t_first_row}:F{t_last_row})",
            f"=MIN(G{t_first_row}:G{t_last_row})",
            f"=MAX(H{t_first_row}:H{t_last_row})",
            f"=MAX(I{t_first_row}:I{t_last_row})",
            f"=MAX(J{t_first_row}:J{t_last_row})",
            f"=AVERAGE(K{t_first_row}:K{t_last_row})",
            "",
        ]
        cur, t_hdr_row, t_last_row = _write_table(
            ws, cur, t_headers, t_rows,
            formats={2: "#,##0", 3: "0.0%", 4: "0.00%", 5: "0.00%", 6: "0.00%", 7: "0.00%", 8: "0.000", 9: "0.000", 10: "0.00%", 11: "0.0%"},
            total_row=t_total,
        )
        _apply_pos_neg_cf(ws, f"E{t_first_row}:F{t_last_row}")

    # Walk-Forward OOS & Cross-Stock Leaderboard
    wf = ctx["primary_wf"]
    if wf and wf.get("status") == "ok":
        cur = _sub_header(ws, cur, f"Table B2 — Walk-Forward Out-of-Sample Validation ({ctx['primary_ticker']})", max_col=15)
        wf_df: pd.DataFrame = wf["folds"]
        wf_rows = []
        for _, r in wf_df.iterrows():
            wf_rows.append([
                int(r["Fold"]),
                r["Train End"],
                r["Test Period"],
                int(r["OOS Bars"]),
                r["Selected Strategy"],
                float(r["Train Sharpe"]),
                float(r["OOS Sharpe"]),
                float(r["OOS Return (%)"]) / 100.0,
                float(r["Buy & Hold OOS (%)"]) / 100.0,
            ])
        wf_first = cur + 1
        wf_last = wf_first + len(wf_rows) - 1
        wf_total = [
            "OOS Average / Decay",
            "",
            f"Sharpe Decay: {wf['sharpe_decay']:+.3f}",
            f"=SUM(D{wf_first}:D{wf_last})",
            "",
            f"=AVERAGE(F{wf_first}:F{wf_last})",
            f"=AVERAGE(G{wf_first}:G{wf_last})",
            f"=AVERAGE(H{wf_first}:H{wf_last})",
            f"=AVERAGE(I{wf_first}:I{wf_last})",
        ]
        cur, _, _ = _write_table(
            ws, cur, ["Fold", "Train End", "Test Period", "OOS Bars", "Selected Strategy", "Train Sharpe", "OOS Sharpe", "OOS Return", "B&H OOS Return"],
            wf_rows, formats={3: "#,##0", 5: "0.000", 6: "0.000", 7: "0.00%", 8: "0.00%"}, total_row=wf_total
        )

    if ctx["cross_stock_algo"]:
        cur = _sub_header(ws, cur, "Table B3 — Cross-Stock Strongest Strategy Comparison", max_col=15)
        cs_rows = [
            [r["Ticker"], r["Best Strategy"], r["Trades"], r["Win Rate"], r["Ann Return"], r["Max Drawdown"], r["Sharpe"], r["B&H Return"], r["B&H Sharpe"]]
            for r in ctx["cross_stock_algo"]
        ]
        cur, _, _ = _write_table(
            ws, cur, ["Ticker", "Top Strategy", "Trades", "Win Rate", "Ann. Return", "Max DD", "Sharpe", "B&H Return", "B&H Sharpe"],
            cs_rows, formats={2: "#,##0", 3: "0.0%", 4: "0.00%", 5: "0.00%", 6: "0.000", 7: "0.00%", 8: "0.000"}
        )

    # Reserve Chart Bands for Section B (5 charts across 3 bands)
    secB_chart_r1 = cur
    cur += 19
    secB_chart_r2 = cur
    cur += 19
    secB_chart_r3 = cur
    cur += 19

    # ===== SECTION C: GARCH VOLATILITY =====
    cur = _section_header(ws, cur, "SECTION C — GARCH(1,1) CONDITIONAL VOLATILITY & DIAGNOSTICS", max_col=15)
    garch_map: dict[str, dict[str, Any]] = ctx["garch_by_ticker"]
    g_headers = [
        "Ticker",
        "Omega",
        "Alpha[1]",
        "Beta[1]",
        "Persistence",
        "Latest Cond. Vol",
        "Unconditional Vol",
        "Converged",
        "AIC",
        "BIC",
        "Ljung-Box Q^2 p",
        "Volatility Regime",
    ]
    g_rows = []
    g_first_row = cur + 1
    for idx, t in enumerate(tickers):
        g = garch_map.get(t, {})
        r_num = g_first_row + idx
        if g.get("status") == "ok":
            g_rows.append([
                t,
                g["omega"],
                g["alpha1"],
                g["beta1"],
                f"=C{r_num}+D{r_num}",
                g["latest_cond_vol_ann"] / 100.0,
                g["unconditional_vol_ann"] / 100.0,
                "Yes" if g.get("converged", True) else "No",
                g["aic"],
                g["bic"],
                g["lb_sq_pvalue"],
                g["regime"],
            ])
        else:
            g_rows.append([t, None, None, None, None, None, None, "Insufficient", None, None, None, g.get("reason", "Unavailable")])

    g_hdr_row = cur
    g_last_row = cur + len(g_rows)
    if g_rows:
        cur, g_hdr_row, g_last_row = _write_table(
            ws, cur, g_headers, g_rows,
            formats={1: "0.00000", 2: "0.0000", 3: "0.0000", 4: "0.0000", 5: "0.00%", 6: "0.00%", 8: "#,##0.0", 9: "#,##0.0", 10: "0.0000"},
        )

    # Reserve Chart Bands for Section C (3 charts across 2 bands)
    secC_chart_r1 = cur
    cur += 19
    secC_chart_r2 = cur
    cur += 19

    # ===== BOTTOM APPENDIX DATA SERIES FOR SHEET 2 CHARTS =====
    cur = _section_header(ws, cur, "APPENDIX: CHART SOURCE SERIES (EFFICIENT FRONTIER, TRADING SIGNALS & GARCH)", max_col=15)

    # App 1: Efficient Frontier Curve
    ef_df: pd.DataFrame = ctx["ef_df"]
    if not ef_df.empty:
        ef_rows = [[float(r["Volatility (%)"]) / 100.0, float(r["Return (%)"]) / 100.0] for _, r in ef_df.iterrows()]
        cur, ef_hdr, ef_last = _write_table(ws, cur, ["Frontier Vol", "Frontier Return"], ef_rows, formats={0: "0.00%", 1: "0.00%"})

        sc_ef = ScatterChart()
        sc_ef.title = "Efficient Frontier with Optimal Portfolios"
        sc_ef.style = 2
        sc_ef.x_axis.title = "Annualised Volatility"
        sc_ef.y_axis.title = "Annualised Return"
        sc_ef.x_axis.number_format = "0.0%"
        sc_ef.y_axis.number_format = "0.0%"
        sc_ef.width = 15.6
        sc_ef.height = 8.6
        ef_x = Reference(ws, min_col=1, min_row=ef_hdr + 1, max_row=ef_last)
        ef_y = Reference(ws, min_col=2, min_row=ef_hdr + 1, max_row=ef_last)
        s_ef = Series(ef_y, xvalues=ef_x, title="Efficient Frontier")
        s_ef.graphicalProperties.line.solidFill = CHART_PALETTE[0]
        s_ef.graphicalProperties.line.width = 24000
        sc_ef.series.append(s_ef)

        for idx, p in enumerate(port_allocs):
            pr = p_first_row + idx
            px = Reference(ws, min_col=3, min_row=pr, max_row=pr)
            py = Reference(ws, min_col=2, min_row=pr, max_row=pr)
            sp = Series(py, xvalues=px, title=p.name)
            sp.marker.symbol = "diamond"
            sp.marker.size = 9
            sp.graphicalProperties.line.noFill = True
            sp.marker.graphicalProperties.solidFill = CHART_PALETTE[(idx + 1) % len(CHART_PALETTE)]
            sc_ef.series.append(sp)
        ws.add_chart(sc_ef, f"A{secA_chart_r1}")

    # Chart A2: Portfolio Allocation Comparison
    if port_allocs and tickers:
        ca2 = BarChart()
        ca2.type = "bar"
        ca2.grouping = "stacked"
        ca2.overlap = 100
        ca2.title = "Portfolio Allocation Comparison Across Strategies"
        ca2.style = 2
        ca2.x_axis.number_format = "0%"
        ca2.width = 15.6
        ca2.height = 8.6
        ca2_data = Reference(ws, min_col=2, max_col=1 + len(port_allocs), min_row=w_hdr_row, max_row=w_last_row)
        ca2_cats = Reference(ws, min_col=1, min_row=w_first_row, max_row=w_last_row)
        ca2.add_data(ca2_data, titles_from_data=True)
        ca2.set_categories(ca2_cats)
        for i in range(len(port_allocs)):
            if i < len(ca2.series):
                ca2.series[i].graphicalProperties.solidFill = CHART_PALETTE[i % len(CHART_PALETTE)]
        ws.add_chart(ca2, f"I{secA_chart_r1}")

    # Chart A3: Risk-Return Comparison
    if p_rows:
        ca3 = BarChart()
        ca3.type = "col"
        ca3.grouping = "clustered"
        ca3.title = "Optimised Portfolio Risk-Return Comparison"
        ca3.style = 2
        ca3.y_axis.number_format = "0.0%"
        ca3.width = 24.0
        ca3.height = 8.6
        ca3_data = Reference(ws, min_col=2, max_col=3, min_row=p_hdr_row, max_row=p_last_data)
        ca3_cats = Reference(ws, min_col=1, min_row=p_first_row, max_row=p_last_data)
        ca3.add_data(ca3_data, titles_from_data=True)
        ca3.set_categories(ca3_cats)
        for i in range(2):
            if i < len(ca3.series):
                ca3.series[i].graphicalProperties.solidFill = CHART_PALETTE[i]
        ws.add_chart(ca3, f"A{secA_chart_r2}")

    # App 2: Trading Price, Indicators, Equity & Drawdown Series
    if algo and "indicators" in algo:
        ind: pd.DataFrame = algo["indicators"]
        best_s = algo["best_strategy"]
        best_res = algo["results"][best_s]
        bh_res = algo["results"]["Buy & Hold (Benchmark)"]
        comb_res = algo["results"]["Combined Strategy"]

        sig_df = best_res.signals
        ts_df = pd.DataFrame({
            "Close": ind["Close"],
            "SMA_Fast": ind["SMA_fast"],
            "SMA_Slow": ind["SMA_slow"],
            "RSI": ind["RSI"],
            "MACD": ind["MACD"],
            "MACD_Signal": ind["MACD_signal"],
            "Best_Equity": best_res.series["Equity"].reindex(ind.index),
            "Combined_Equity": comb_res.series["Equity"].reindex(ind.index),
            "BH_Equity": bh_res.series["Equity"].reindex(ind.index),
            "Best_DD": best_res.series["Drawdown"].reindex(ind.index),
            "BH_DD": bh_res.series["Drawdown"].reindex(ind.index),
        }).dropna(subset=["Close"])
        # Preserve exact buy/sell markers before downsampling
        buy_marker = np.where(sig_df["BuySignal"].reindex(ts_df.index).fillna(False), ts_df["Close"], np.nan)
        sell_marker = np.where(sig_df["SellSignal"].reindex(ts_df.index).fillna(False), ts_df["Close"], np.nan)
        ts_df["Buy_Signal"] = buy_marker
        ts_df["Sell_Signal"] = sell_marker

        ts_ds = _downsample_df(ts_df, max_points=95)
        ts_headers = ["Date", "Close", f"SMA {sma_fast}", f"SMA {sma_slow}", "Buy Entry", "Sell Exit", "RSI (14)", "RSI Upper (70)", "RSI Lower (30)", "MACD", "MACD Signal", f"{best_s} Wealth", "Combined Wealth", "Buy & Hold Wealth", f"{best_s} DD", "B&H DD"]
        ts_rows = []
        for dt, r in ts_ds.iterrows():
            ts_rows.append([
                dt.strftime("%Y-%m-%d"),
                r["Close"],
                r["SMA_Fast"],
                r["SMA_Slow"],
                r["Buy_Signal"],
                r["Sell_Signal"],
                r["RSI"],
                70.0,
                30.0,
                r["MACD"],
                r["MACD_Signal"],
                r["Best_Equity"],
                r["Combined_Equity"],
                r["BH_Equity"],
                r["Best_DD"],
                r["BH_DD"],
            ])
        ts_fmts = {1: "#,##0.00", 2: "#,##0.00", 3: "#,##0.00", 4: "#,##0.00", 5: "#,##0.00", 6: "0.0", 9: "0.00", 10: "0.00", 11: "0.000", 12: "0.000", 13: "0.000", 14: "0.00%", 15: "0.00%"}
        cur, ts_hdr, ts_last = _write_table(ws, cur, ts_headers, ts_rows, formats=ts_fmts)
        ts_cats = Reference(ws, min_col=1, min_row=ts_hdr + 1, max_row=ts_last)

        # Chart B1: Price + MAs + Buy/Sell Trade Signals
        cb1 = LineChart()
        cb1.title = f"{ctx['primary_ticker']} Price, Moving Averages & Trade Signals"
        cb1.style = 2
        cb1.y_axis.title = "Price"
        cb1.width = 15.6
        cb1.height = 8.6
        cb1.add_data(Reference(ws, min_col=2, max_col=6, min_row=ts_hdr, max_row=ts_last), titles_from_data=True)
        cb1.set_categories(ts_cats)
        for i in range(3):
            _style_chart_series(cb1, i)
        if len(cb1.series) >= 5:
            cb1.series[3].graphicalProperties.line.noFill = True
            cb1.series[3].marker.symbol = "triangle"
            cb1.series[3].marker.size = 7
            cb1.series[3].marker.graphicalProperties.solidFill = "059669"
            cb1.series[4].graphicalProperties.line.noFill = True
            cb1.series[4].marker.symbol = "diamond"
            cb1.series[4].marker.size = 7
            cb1.series[4].marker.graphicalProperties.solidFill = "DC2626"
        ws.add_chart(cb1, f"A{secB_chart_r1}")

        # Chart B2: RSI (14)
        cb2 = LineChart()
        cb2.title = f"{ctx['primary_ticker']} RSI (14) Indicator"
        cb2.style = 2
        cb2.y_axis.scaling.min = 0
        cb2.y_axis.scaling.max = 100
        cb2.width = 15.6
        cb2.height = 8.6
        cb2.add_data(Reference(ws, min_col=7, max_col=9, min_row=ts_hdr, max_row=ts_last), titles_from_data=True)
        cb2.set_categories(ts_cats)
        _style_chart_series(cb2, 0)
        ws.add_chart(cb2, f"I{secB_chart_r1}")

        # Chart B3: MACD
        cb3 = LineChart()
        cb3.title = f"{ctx['primary_ticker']} MACD (12, 26, 9)"
        cb3.style = 2
        cb3.width = 15.6
        cb3.height = 8.6
        cb3.add_data(Reference(ws, min_col=10, max_col=11, min_row=ts_hdr, max_row=ts_last), titles_from_data=True)
        cb3.set_categories(ts_cats)
        for i in range(2):
            _style_chart_series(cb3, i)
        ws.add_chart(cb3, f"A{secB_chart_r2}")

        # Chart B4: Strategy Cumulative Returns vs Buy & Hold
        cb4 = LineChart()
        cb4.title = "Strategy Cumulative Wealth vs Buy & Hold"
        cb4.style = 2
        cb4.y_axis.title = "Wealth Multiple (1.0 Start)"
        cb4.width = 15.6
        cb4.height = 8.6
        cb4.add_data(Reference(ws, min_col=12, max_col=14, min_row=ts_hdr, max_row=ts_last), titles_from_data=True)
        cb4.set_categories(ts_cats)
        for i in range(3):
            _style_chart_series(cb4, i)
        ws.add_chart(cb4, f"I{secB_chart_r2}")

        # Chart B5: Strategy Drawdown Comparison
        cb5 = LineChart()
        cb5.title = "Strategy vs Buy & Hold Drawdown"
        cb5.style = 2
        cb5.y_axis.number_format = "0.0%"
        cb5.width = 24.0
        cb5.height = 8.6
        cb5.add_data(Reference(ws, min_col=15, max_col=16, min_row=ts_hdr, max_row=ts_last), titles_from_data=True)
        cb5.set_categories(ts_cats)
        for i in range(2):
            _style_chart_series(cb5, i)
        ws.add_chart(cb5, f"A{secB_chart_r3}")

    # App 3: GARCH Conditional Vol vs Rolling Realised Vol
    prim_g = garch_map.get(ctx["primary_ticker"], {})
    if prim_g.get("status") == "ok" and not cleaned.simple_returns.empty:
        r_p = cleaned.simple_returns[ctx["primary_ticker"]]
        roll_v = (r_p.rolling(20).std() * np.sqrt(cfg.periods_per_year)).rename("Rolling_20_Vol")
        g_vol = (prim_g["cond_vol_series"] / 100.0).rename("GARCH_Cond_Vol")
        gv_df = pd.concat([g_vol, roll_v], axis=1).dropna()
        gv_ds = _downsample_df(gv_df, max_points=95)
        gv_rows = [[dt.strftime("%Y-%m-%d"), r["GARCH_Cond_Vol"], r["Rolling_20_Vol"]] for dt, r in gv_ds.iterrows()]
        cur, gv_hdr, gv_last = _write_table(
            ws, cur, ["Date", f"{ctx['primary_ticker']} GARCH(1,1) Vol", f"{ctx['primary_ticker']} Rolling 20-Bar Vol"],
            gv_rows, formats={1: "0.00%", 2: "0.00%"}
        )
        gv_cats = Reference(ws, min_col=1, min_row=gv_hdr + 1, max_row=gv_last)

        # Chart C1: Conditional Vol Over Time
        cc1 = LineChart()
        cc1.title = f"{ctx['primary_ticker']} GARCH(1,1) Conditional Volatility Over Time"
        cc1.style = 2
        cc1.y_axis.number_format = "0.0%"
        cc1.width = 15.6
        cc1.height = 8.6
        cc1.add_data(Reference(ws, min_col=2, max_col=2, min_row=gv_hdr, max_row=gv_last), titles_from_data=True)
        cc1.set_categories(gv_cats)
        _style_chart_series(cc1, 0)
        ws.add_chart(cc1, f"A{secC_chart_r1}")

        # Chart C2: Rolling vs GARCH Vol
        cc2 = LineChart()
        cc2.title = "Rolling 20-Bar Realised vs GARCH(1,1) Volatility"
        cc2.style = 2
        cc2.y_axis.number_format = "0.0%"
        cc2.width = 15.6
        cc2.height = 8.6
        cc2.add_data(Reference(ws, min_col=2, max_col=3, min_row=gv_hdr, max_row=gv_last), titles_from_data=True)
        cc2.set_categories(gv_cats)
        for i in range(2):
            _style_chart_series(cc2, i)
        ws.add_chart(cc2, f"I{secC_chart_r1}")

    # Chart C3: Cross-Stock GARCH Volatility Comparison
    if g_rows:
        cc3 = BarChart()
        cc3.type = "col"
        cc3.grouping = "clustered"
        cc3.title = "GARCH(1,1) Volatility Comparison Across Stocks"
        cc3.style = 2
        cc3.y_axis.number_format = "0.0%"
        cc3.width = 24.0
        cc3.height = 8.6
        cc3.add_data(Reference(ws, min_col=6, max_col=7, min_row=g_hdr_row, max_row=g_last_row), titles_from_data=True)
        cc3.set_categories(Reference(ws, min_col=1, min_row=g_hdr_row + 1, max_row=g_last_row))
        for i in range(2):
            if i < len(cc3.series):
                cc3.series[i].graphicalProperties.solidFill = CHART_PALETTE[i]
        ws.add_chart(cc3, f"A{secC_chart_r2}")

    _finalize_column_widths(ws, 15, {1: 24, 2: 20, 3: 22})


def _build_sheet_econometrics_decision(wb: Workbook, ctx: dict[str, Any]) -> None:
    ws = wb.create_sheet(title=SHEET_ECON_DEC)
    cfg: AnalysisConfig = ctx["config"]
    econ = ctx["econ"]
    dec_bundle = ctx["dec_bundle"]
    decisions = dec_bundle.get("decisions", [])

    cur = _sheet_banner(
        ws,
        "FINANCIAL ECONOMETRICS & DYNAMIC INVESTMENT DECISION ENGINE",
        f"Risk Appetite: {cfg.risk_appetite} | Horizon: {cfg.horizon_years}Y | Capital: {cfg.investment_amount:,.0f}",
        max_col=15,
    )

    # ===== SECTION A: FINANCIAL ECONOMETRICS =====
    econ_note = f"Y: {econ.get('dep_var', 'N/A')} | X: {econ.get('indep_var', 'N/A')} | Lags: {econ.get('max_lags', 'N/A')}" if econ.get("status") == "ok" else "Unavailable"
    cur = _section_header(ws, cur, "SECTION A — FINANCIAL ECONOMETRICS (DLM, ARDL, KOYCK, VAR, VECM)", max_col=15, right_note=econ_note)

    u_dlm = econ.get("u_dlm", {})
    r_dlm = econ.get("r_dlm", {})
    k_dlm = econ.get("k_dlm", {})
    ardl = econ.get("ardl", {})
    var_res = econ.get("var", {})
    vecm_res = econ.get("vecm", {})

    if econ.get("status") == "ok":
        # Table A1: ADF Stationarity
        cur = _sub_header(ws, cur, "Table A1 — Augmented Dickey-Fuller (ADF) Stationarity Tests on Log Prices", max_col=15)
        adf_df: pd.DataFrame = econ["adf_df"]
        cur, _, _ = _write_table(
            ws, cur, list(adf_df.columns), adf_df.values.tolist(),
            formats={1: "0.0000", 2: "0.0000", 3: "0.0000", 4: "0.0000"},
        )

        # Table A2: Unrestricted & Restricted Almon DLM Coefficients with 95% CIs
        if u_dlm.get("status") == "ok" and r_dlm.get("status") == "ok":
            cur = _sub_header(ws, cur, f"Table A2 — Distributed Lag Coefficients ({econ['indep_var']} -> {econ['dep_var']})", max_col=15)
            uc = u_dlm["coef_table"]
            rc = r_dlm["betas"].values
            dlm_rows = []
            for idx, row in uc.iterrows():
                term = str(row["Term"])
                r_coef = float(rc[idx - 1]) if term.startswith("Lag_") and (idx - 1) < len(rc) else None
                dlm_rows.append([
                    term,
                    row["Coefficient"],
                    row["Std Error"],
                    row["t-stat"],
                    row["p-value"],
                    row["CI Lower (95%)"],
                    row["CI Upper (95%)"],
                    r_coef,
                ])
            dlm_rows.append([
                "Nested F-Test (Restricted vs Unres.)",
                r_dlm.get("f_stat_vs_unrestricted"),
                None,
                None,
                r_dlm.get("f_pvalue"),
                None,
                None,
                "Restriction Holds" if r_dlm.get("restriction_valid") else "Unrestricted Preferred",
            ])
            cur, _, _ = _write_table(
                ws, cur,
                ["Term", "Unres. Coef", "Std Error", "t-stat", "p-value", "95% CI Lower", "95% CI Upper", "Restricted Almon Coef"],
                dlm_rows, formats={1: "0.00000", 2: "0.00000", 3: "0.000", 4: "0.0000", 5: "0.00000", 6: "0.00000", 7: "0.00000"},
            )

        # Table A3: Koyck & Lag Summary
        if u_dlm.get("status") == "ok" and r_dlm.get("status") == "ok" and k_dlm.get("status") == "ok":
            cur = _sub_header(ws, cur, "Table A3 — Koyck Model & Lag Structure Comparison (Mean, Median, Weighted Lags)", max_col=15)
            lag_rows = []
            for m_lbl, obj in [("Unrestricted DLM", u_dlm), ("Restricted Almon DLM", r_dlm), ("Koyck Geometric DLM", k_dlm)]:
                d = obj["diagnostics"]
                lag_rows.append([
                    m_lbl,
                    obj.get("short_run"),
                    obj.get("long_run"),
                    obj.get("lambda") if m_lbl.startswith("Koyck") else None,
                    obj.get("mean_lag"),
                    obj.get("median_lag"),
                    obj.get("weighted_lag"),
                    d.get("aic"),
                    d.get("bic"),
                    d.get("r2"),
                    d.get("dw"),
                ])
            cur, _, _ = _write_table(
                ws, cur,
                ["Model", "Short-Run", "Long-Run", "Koyck Lambda", "Mean Lag", "Median Lag", "Weighted Lag", "AIC", "BIC", "R-squared", "Durbin-Watson"],
                lag_rows, formats={1: "0.0000", 2: "0.0000", 3: "0.0000", 4: "0.00", 5: "0.00", 6: "0.00", 7: "0.0", 8: "0.0", 9: "0.0000", 10: "0.00"},
            )

        # Table A4: ARDL / UECM Summary
        cur = _sub_header(ws, cur, f"Table A4 — ARDL / UECM Long-Run & Short-Run Dynamics (log {econ['dep_var']})", max_col=15)
        if ardl.get("status") == "ok":
            ardl_meta = [
                ["ARDL Order", ardl["order"], "ECT (Adjustment Speed)", ardl["ect"], "ECT p-value", ardl["ect_pvalue"]],
                ["Bounds F-Stat", ardl["bounds_F"], "95% Bounds [I(0), I(1)]", f"[{ardl['bounds_I0_95']:.2f}, {ardl['bounds_I1_95']:.2f}]", "Bounds Verdict", ardl["bounds_verdict"]],
                ["Half-Life (Bars)", ardl["half_life_bars"], "AIC / BIC", f"{ardl['diagnostics']['aic']:.1f} / {ardl['diagnostics']['bic']:.1f}", "Ljung-Box / JB p", f"{ardl['diagnostics']['lb_pvalue']:.3f} / {ardl['diagnostics']['jb_pvalue']:.3f}"],
            ]
            cur, _, _ = _write_table(ws, cur, ["Metric", "Value", "Metric ", "Value ", "Metric  ", "Value  "], ardl_meta)
            if not ardl["short_run_df"].empty:
                cur, _, _ = _write_table(
                    ws, cur, list(ardl["short_run_df"].columns), ardl["short_run_df"].values.tolist(),
                    formats={1: "0.0000", 2: "0.0000", 3: "0.0000", 4: "0.0000"},
                )
        else:
            cur, _, _ = _write_table(ws, cur, ["ARDL Status"], [[ardl.get("reason", "Unavailable")]])

        # Table A5: VAR, Granger Causality, Johansen & VECM
        cur = _sub_header(ws, cur, "Table A5 — VAR Lag Selection, Granger Causality p-values & Johansen Cointegration", max_col=15)
        if var_res.get("status") == "ok":
            vars_list = var_res["variables"]
            gc_df: pd.DataFrame = var_res["granger_matrix"]
            gc_rows = [[v] + [gc_df.loc[v, c] if pd.notna(gc_df.loc[v, c]) else None for c in vars_list] for v in vars_list]
            cur, _, _ = _write_table(
                ws, cur, ["Granger Cause (Row -> Col)"] + vars_list, gc_rows,
                formats={i: "0.0000" for i in range(1, 1 + len(vars_list))},
            )
            ws.merge_cells(f"A{cur}:O{cur}")
            ws[f"A{cur}"] = (
                f"VAR({var_res['k_ar']}) Stability: {'Stable (roots inside unit circle)' if var_res['is_stable'] else 'Unstable'} | "
                f"AIC: {var_res['diagnostics']['aic']:.2f}, BIC: {var_res['diagnostics']['bic']:.2f}, Whiteness p: {var_res['diagnostics']['whiteness_pvalue']:.4f}. "
                "Caveat: Granger p < 0.05 indicates predictive precedence, not structural economic causality."
            )
            ws[f"A{cur}"].font = FONT_NOTE
            ws[f"A{cur}"].fill = FILL_NOTE
            ws.row_dimensions[cur].height = 24
            cur += 2

        if "johansen_table" in vecm_res:
            j_df = vecm_res["johansen_table"]
            cur, _, _ = _write_table(ws, cur, list(j_df.columns), j_df.values.tolist(), formats={1: "0.000", 2: "0.000", 3: "0.000", 4: "0.000", 5: "0.000", 6: "0.000"})
            if vecm_res.get("status") == "ok":
                cur, _, _ = _write_table(ws, cur, ["VECM Asset"] + list(vecm_res["beta_df"].columns), vecm_res["beta_df"].reset_index().values.tolist(), formats={1: "0.0000", 2: "0.0000"})
            else:
                cur, _, _ = _write_table(ws, cur, ["VECM Status"], [[vecm_res.get("reason", "No cointegration at 5%.")]])

    else:
        cur, _, _ = _write_table(ws, cur, ["Econometrics Status"], [["Insufficient aligned return bars for econometric estimation."]])

    # Reserve Chart Bands for Section A (4 charts across 2 bands)
    econ_chart_r1 = cur
    cur += 19
    econ_chart_r2 = cur
    cur += 19

    # ===== SECTION B: INVESTMENT DECISION ENGINE =====
    cur = _section_header(ws, cur, "SECTION B — DYNAMIC INVESTMENT DECISION ENGINE", max_col=15, right_note=f"Profile: {cfg.risk_appetite} | Horizon: {cfg.horizon_years}Y")

    # Table B1: Scoring Methodology & Pillar Weights Anchor
    cur = _sub_header(ws, cur, "Table B1 — Transparent Scoring Methodology & Pillar Weights (Live Formula Anchors)", max_col=15)
    w_prof = DEFAULT_PILLAR_WEIGHTS[cfg.risk_appetite]
    w_first_row = cur + 1
    w_rows = [
        [PILLAR_LABELS["risk_adjusted"], w_prof["risk_adjusted"], "Sharpe, Sortino & excess return vs benchmark"],
        [PILLAR_LABELS["portfolio_div"], w_prof["portfolio_div"], "Risk-appetite optimal weight, diversification benefit & risk share efficiency"],
        [PILLAR_LABELS["downside_garch"], w_prof["downside_garch"], "Annualised vol, Max DD, 95% CVaR & GARCH(1,1) conditional vol percentile"],
        [PILLAR_LABELS["algo_walkforward"], w_prof["algo_walkforward"], "Walk-forward OOS Sharpe, OOS excess return, win rate & consensus signal"],
        [PILLAR_LABELS["econometric_regime"], w_prof["econometric_regime"], "Markov regime favourability, ARDL equilibrium adjustment & VAR own-FEVD share"],
    ]
    w_last_row = w_first_row + len(w_rows) - 1
    w_total = ["Total Pillar Weight", f"=SUM(B{w_first_row}:B{w_last_row})", "Overall Score (0-100) = weighted sum of 5 pillars | Model Status: Aligned, Models Disagree, or Risk Cap Exceeded (non-directive research metrics)"]
    cur, _, _ = _write_table(ws, cur, ["Analytical Pillar", "Configured Weight", "Underlying Model Inputs & Threshold Rules"], w_rows, formats={1: "0.0%"}, total_row=w_total)

    # Table B2: Stock-Wise Dynamic Investment Assessment (uses SUMPRODUCT referencing Table B1!)
    cur = _sub_header(ws, cur, "Table B2 — Stock-Wise Dynamic Investment Assessment & Allocation", max_col=15)
    dec_headers = [
        "Ticker",
        "Company",
        "Return Score",
        "Div. Score",
        "Downside Safety",
        "Risk Score",
        "Trading Score",
        "Econ. Score",
        "Overall Score",
        "Horizon Suitability",
        "Model Status",
        "Suggested Weight",
        "Suggested Capital",
        "Analytical Rationale & Key Risks",
    ]
    dec_first_row = cur + 1
    dec_rows = []
    cap_anchor = f"'{SHEET_OVERVIEW}'!$D$7"
    w_range = f"$B${w_first_row}:$B${w_last_row}"

    for idx, d in enumerate(decisions):
        r = dec_first_row + idx
        ps = d.pillar_scores
        rationale_txt = f"{d.score_explanation} Risks: {d.invalidation_risks[0] if d.invalidation_risks else 'Monitor regime shifts.'}"
        if ps:
            # Map column order: C=risk_adjusted, D=portfolio_div, E=downside_garch, G=algo_walkforward, H=econometric_regime
            # Use explicit SUMPRODUCT across non-contiguous columns via weighted linear formula referencing Table B1 weights
            overall_formula = (
                f"=C{r}*$B${w_first_row}+D{r}*$B${w_first_row+1}+E{r}*$B${w_first_row+2}"
                f"+G{r}*$B${w_first_row+3}+H{r}*$B${w_first_row+4}"
            )
            risk_formula = f"=100-E{r}"
            dec_rows.append([
                d.ticker,
                d.company_name,
                ps.get("risk_adjusted", 50.0),
                ps.get("portfolio_div", 50.0),
                ps.get("downside_garch", 50.0),
                risk_formula,
                ps.get("algo_walkforward", 50.0),
                ps.get("econometric_regime", 50.0),
                overall_formula,
                d.horizon_suitability,
                d.classification,
                float(d.suggested_weight_pct) / 100.0,
                f"=L{r}*{cap_anchor}",
                rationale_txt,
            ])
        else:
            dec_rows.append([
                d.ticker, d.company_name, None, None, None, None, None, None, None,
                d.horizon_suitability, d.classification, 0.0, f"=L{r}*{cap_anchor}", rationale_txt,
            ])

    dec_hdr_row = cur
    dec_last_row = dec_first_row + max(len(dec_rows) - 1, 0)
    if dec_rows:
        dec_total = [
            "Universe Average / Total",
            f"{len(dec_rows)} Assets",
            f"=AVERAGE(C{dec_first_row}:C{dec_last_row})",
            f"=AVERAGE(D{dec_first_row}:D{dec_last_row})",
            f"=AVERAGE(E{dec_first_row}:E{dec_last_row})",
            f"=AVERAGE(F{dec_first_row}:F{dec_last_row})",
            f"=AVERAGE(G{dec_first_row}:G{dec_last_row})",
            f"=AVERAGE(H{dec_first_row}:H{dec_last_row})",
            f"=AVERAGE(I{dec_first_row}:I{dec_last_row})",
            "",
            f'=COUNTIF(K{dec_first_row}:K{dec_last_row},"Aligned")&" Aligned"',
            f"=SUM(L{dec_first_row}:L{dec_last_row})",
            f"=SUM(M{dec_first_row}:M{dec_last_row})",
            "Formula verification: Overall Score links live to Table B1 weights; Capital links live to Investment Overview.",
        ]
        cur, dec_hdr_row, dec_last_row = _write_table(
            ws, cur, dec_headers, dec_rows,
            formats={2: "0.0", 3: "0.0", 4: "0.0", 5: "0.0", 6: "0.0", 7: "0.0", 8: "0.0", 11: "0.0%", 12: "#,##0"},
            total_row=dec_total, enable_filter=True,
        )
        _apply_status_cf(ws, f"K{dec_first_row}:K{dec_last_row}")

    # Table B3: Risk Appetite Sensitivity Pivot Matrix
    cur = _sub_header(ws, cur, "Table B3 — Risk Appetite Sensitivity Across Conservative, Moderate & Aggressive Profiles", max_col=15)
    sens_rows = []
    for d in decisions:
        if not d.appetite_sensitivity.empty:
            s_map = d.appetite_sensitivity.set_index("Risk Appetite")
            sens_rows.append([
                d.ticker,
                s_map.loc["Conservative", "Overall Score"],
                s_map.loc["Conservative", "Model Status"],
                float(s_map.loc["Conservative", "Suggested Weight (%)"]) / 100.0,
                s_map.loc["Moderate", "Overall Score"],
                s_map.loc["Moderate", "Model Status"],
                float(s_map.loc["Moderate", "Suggested Weight (%)"]) / 100.0,
                s_map.loc["Aggressive", "Overall Score"],
                s_map.loc["Aggressive", "Model Status"],
                float(s_map.loc["Aggressive", "Suggested Weight (%)"]) / 100.0,
            ])
    sens_hdr_row = cur
    sens_first = cur + 1
    sens_last = cur
    if sens_rows:
        cur, sens_hdr_row, sens_last = _write_table(
            ws, cur,
            ["Ticker", "Cons. Score", "Cons. Status", "Cons. Weight", "Mod. Score", "Mod. Status", "Mod. Weight", "Agg. Score", "Agg. Status", "Agg. Weight"],
            sens_rows, formats={1: "0.0", 3: "0.0%", 4: "0.0", 6: "0.0%", 7: "0.0", 9: "0.0%"},
        )
        _apply_status_cf(ws, f"C{sens_first}:C{sens_last}")
        _apply_status_cf(ws, f"F{sens_first}:F{sens_last}")
        _apply_status_cf(ws, f"I{sens_first}:I{sens_last}")

    # Reserve Chart Bands for Section B (5 charts across 3 bands)
    dec_chart_r1 = cur
    cur += 19
    dec_chart_r2 = cur
    cur += 19
    dec_chart_r3 = cur
    cur += 19

    # ===== BOTTOM APPENDIX DATA SERIES FOR SHEET 3 CHARTS =====
    cur = _section_header(ws, cur, "APPENDIX: ECONOMETRIC & DECISION RADAR CHART DATA SERIES", max_col=15)

    # Econometric Chart 1: Lag Coefficients Plot
    if u_dlm.get("status") == "ok" and r_dlm.get("status") == "ok" and k_dlm.get("status") == "ok":
        k_w = k_dlm["geometric_weights"]
        u_b = u_dlm["betas"]
        r_b = r_dlm["betas"]
        lag_plot_rows = []
        for idx, lag_lbl in enumerate(u_b.index):
            lag_plot_rows.append([lag_lbl, float(u_b.iloc[idx]), float(r_b.iloc[idx]), float(k_w.iloc[idx]) if idx < len(k_w) else 0.0])
        cur, lp_hdr, lp_last = _write_table(
            ws, cur, ["Lag", "Unrestricted Beta", "Almon Restricted Beta", "Koyck Weight"], lag_plot_rows,
            formats={1: "0.0000", 2: "0.0000", 3: "0.0000"},
        )
        ec1 = BarChart()
        ec1.type = "col"
        ec1.grouping = "clustered"
        ec1.title = f"Lag Coefficient Plot ({econ['indep_var']} -> {econ['dep_var']})"
        ec1.style = 2
        ec1.width = 15.6
        ec1.height = 8.6
        ec1.add_data(Reference(ws, min_col=2, max_col=4, min_row=lp_hdr, max_row=lp_last), titles_from_data=True)
        ec1.set_categories(Reference(ws, min_col=1, min_row=lp_hdr + 1, max_row=lp_last))
        for i in range(3):
            if i < len(ec1.series):
                ec1.series[i].graphicalProperties.solidFill = CHART_PALETTE[i]
        ws.add_chart(ec1, f"A{econ_chart_r1}")

    # Econometric Charts 2 & 3: VAR IRF & FEVD
    if var_res.get("status") == "ok":
        vars_list = var_res["variables"]
        orth_irf = var_res["orth_irfs"]  # [h, resp, impulse=0]
        fevd = var_res["fevd_decomp"]  # [target=0, h, shock]

        irf_rows = [[h] + [float(orth_irf[h, v_i, 0]) for v_i in range(len(vars_list))] for h in range(orth_irf.shape[0])]
        cur, irf_hdr, irf_last = _write_table(
            ws, cur, ["Horizon"] + [f"Resp: {v}" for v in vars_list], irf_rows,
            formats={i: "0.00000" for i in range(1, 1 + len(vars_list))},
        )
        ec2 = LineChart()
        ec2.title = f"VAR Orthogonalised IRF (Shock to {vars_list[0]})"
        ec2.style = 2
        ec2.width = 15.6
        ec2.height = 8.6
        ec2.add_data(Reference(ws, min_col=2, max_col=1 + len(vars_list), min_row=irf_hdr, max_row=irf_last), titles_from_data=True)
        ec2.set_categories(Reference(ws, min_col=1, min_row=irf_hdr + 1, max_row=irf_last))
        for i in range(len(vars_list)):
            _style_chart_series(ec2, i)
        ws.add_chart(ec2, f"I{econ_chart_r1}")

        fevd_rows = [[h + 1] + [float(fevd[0, h, s_i]) for s_i in range(len(vars_list))] for h in range(fevd.shape[1])]
        cur, fv_hdr, fv_last = _write_table(
            ws, cur, ["Horizon"] + [f"Shock: {v}" for v in vars_list], fevd_rows,
            formats={i: "0.0%" for i in range(1, 1 + len(vars_list))},
        )
        ec3 = BarChart()
        ec3.type = "col"
        ec3.grouping = "percentStacked"
        ec3.overlap = 100
        ec3.title = f"Forecast Error Variance Decomposition ({vars_list[0]})"
        ec3.style = 2
        ec3.y_axis.number_format = "0%"
        ec3.width = 15.6
        ec3.height = 8.6
        ec3.add_data(Reference(ws, min_col=2, max_col=1 + len(vars_list), min_row=fv_hdr, max_row=fv_last), titles_from_data=True)
        ec3.set_categories(Reference(ws, min_col=1, min_row=fv_hdr + 1, max_row=fv_last))
        for i in range(len(vars_list)):
            if i < len(ec3.series):
                ec3.series[i].graphicalProperties.solidFill = CHART_PALETTE[i % len(CHART_PALETTE)]
        ws.add_chart(ec3, f"A{econ_chart_r2}")

    # Econometric Chart 4: Actual vs Fitted Values (Unrestricted DLM)
    if u_dlm.get("status") == "ok" and "actual_series" in u_dlm:
        af_df = pd.DataFrame({"Actual": u_dlm["actual_series"], "Fitted": u_dlm["fitted_series"]})
        af_ds = _downsample_df(af_df, max_points=85)
        af_rows = [[dt.strftime("%Y-%m-%d"), float(r["Actual"]), float(r["Fitted"])] for dt, r in af_ds.iterrows()]
        cur, af_hdr, af_last = _write_table(ws, cur, ["Date", "Actual Return", "DLM Fitted Return"], af_rows, formats={1: "0.00%", 2: "0.00%"})

        ec4 = LineChart()
        ec4.title = f"Actual vs Fitted Returns ({econ['dep_var']} Unrestricted DLM)"
        ec4.style = 2
        ec4.y_axis.number_format = "0.0%"
        ec4.width = 15.6
        ec4.height = 8.6
        ec4.add_data(Reference(ws, min_col=2, max_col=3, min_row=af_hdr, max_row=af_last), titles_from_data=True)
        ec4.set_categories(Reference(ws, min_col=1, min_row=af_hdr + 1, max_row=af_last))
        for i in range(2):
            _style_chart_series(ec4, i)
        ws.add_chart(ec4, f"I{econ_chart_r2}")

    # Decision Charts 1..5
    if dec_rows:
        # Chart B1: Stock-Wise Investment Score
        dc1 = BarChart()
        dc1.type = "col"
        dc1.title = "Stock-Wise Overall Investment Score"
        dc1.style = 2
        dc1.y_axis.scaling.min = 0
        dc1.y_axis.scaling.max = 100
        dc1.width = 15.6
        dc1.height = 8.6
        dc1.add_data(Reference(ws, min_col=9, min_row=dec_hdr_row, max_row=dec_last_row), titles_from_data=True)
        dc1.set_categories(Reference(ws, min_col=1, min_row=dec_first_row, max_row=dec_last_row))
        dc1.legend = None
        if dc1.series:
            dc1.series[0].graphicalProperties.solidFill = CHART_PALETTE[0]
        ws.add_chart(dc1, f"A{dec_chart_r1}")

        # Chart B2: Risk vs Score Scatter
        dc2 = ScatterChart()
        dc2.title = "Risk Score vs Overall Investment Score"
        dc2.style = 2
        dc2.x_axis.title = "Risk Score (0 Safest - 100 Riskiest)"
        dc2.y_axis.title = "Overall Investment Score"
        dc2.width = 15.6
        dc2.height = 8.6
        for idx, d in enumerate(decisions):
            r = dec_first_row + idx
            xr = Reference(ws, min_col=6, min_row=r, max_row=r)
            yr = Reference(ws, min_col=9, min_row=r, max_row=r)
            s = Series(yr, xvalues=xr, title=d.ticker)
            s.marker.symbol = "circle"
            s.marker.size = 9
            s.graphicalProperties.line.noFill = True
            s.marker.graphicalProperties.solidFill = CHART_PALETTE[idx % len(CHART_PALETTE)]
            dc2.series.append(s)
        ws.add_chart(dc2, f"I{dec_chart_r1}")

        # Chart B3: Radar Chart comparing stocks across all 5 pillars (requires Pillar x Stock matrix)
        scored_decs = [d for d in decisions if d.pillar_scores]
        if scored_decs:
            p_keys = list(PILLAR_LABELS.keys())
            rad_rows = [[PILLAR_LABELS[pk]] + [round(float(d.pillar_scores[pk]), 1) for d in scored_decs] for pk in p_keys]
            cur, rad_hdr, rad_last = _write_table(
                ws, cur, ["Pillar"] + [d.ticker for d in scored_decs], rad_rows,
                formats={i: "0.0" for i in range(1, 1 + len(scored_decs))},
            )
            dc3 = RadarChart()
            dc3.type = "standard"
            dc3.title = "Multi-Pillar Stock Comparison Radar"
            dc3.style = 2
            dc3.y_axis.scaling.min = 0
            dc3.y_axis.scaling.max = 100
            dc3.width = 15.6
            dc3.height = 8.6
            dc3.add_data(Reference(ws, min_col=2, max_col=1 + len(scored_decs), min_row=rad_hdr, max_row=rad_last), titles_from_data=True)
            dc3.set_categories(Reference(ws, min_col=1, min_row=rad_hdr + 1, max_row=rad_last))
            for i in range(len(scored_decs)):
                _style_chart_series(dc3, i)
            ws.add_chart(dc3, f"A{dec_chart_r2}")

        # Chart B4: Risk Appetite Sensitivity Comparison (from Table B3)
        if sens_rows:
            # Write clean compact sensitivity score columns in appendix for clean grouped BarChart
            s_chart_rows = [[r[0], r[1], r[4], r[7]] for r in sens_rows]
            cur, sc_hdr, sc_last = _write_table(
                ws, cur, ["Ticker", "Conservative", "Moderate", "Aggressive"], s_chart_rows,
                formats={1: "0.0", 2: "0.0", 3: "0.0"},
            )
            dc4 = BarChart()
            dc4.type = "col"
            dc4.grouping = "clustered"
            dc4.title = "Risk Appetite Sensitivity (Score Across Profiles)"
            dc4.style = 2
            dc4.y_axis.scaling.min = 0
            dc4.y_axis.scaling.max = 100
            dc4.width = 15.6
            dc4.height = 8.6
            dc4.add_data(Reference(ws, min_col=2, max_col=4, min_row=sc_hdr, max_row=sc_last), titles_from_data=True)
            dc4.set_categories(Reference(ws, min_col=1, min_row=sc_hdr + 1, max_row=sc_last))
            for i in range(3):
                if i < len(dc4.series):
                    dc4.series[i].graphicalProperties.solidFill = CHART_PALETTE[i]
            ws.add_chart(dc4, f"I{dec_chart_r2}")

        # Chart B5: Recommended Portfolio Allocation
        dc5 = PieChart()
        dc5.title = f"Recommended Portfolio Allocation ({cfg.risk_appetite})"
        dc5.style = 2
        dc5.width = 15.6
        dc5.height = 8.6
        dc5.add_data(Reference(ws, min_col=12, min_row=dec_hdr_row, max_row=dec_last_row), titles_from_data=True)
        dc5.set_categories(Reference(ws, min_col=1, min_row=dec_first_row, max_row=dec_last_row))
        ws.add_chart(dc5, f"A{dec_chart_r3}")

    _finalize_column_widths(ws, 15, {1: 24, 2: 24, 10: 24, 11: 22, 14: 44})


def generate_three_sheet_excel(ctx: dict[str, Any]) -> bytes:
    """Create the exact 3-worksheet institutional Excel workbook and return bytes."""
    wb = Workbook()
    # Remove default sheet after creating the 3 structured sheets
    default_ws = wb.active

    _build_sheet_overview(wb, ctx)
    _build_sheet_portfolio_trading(wb, ctx)
    _build_sheet_econometrics_decision(wb, ctx)

    if default_ws in wb.worksheets and len(wb.worksheets) > 3:
        wb.remove(default_ws)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
