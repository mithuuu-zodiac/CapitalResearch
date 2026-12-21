"""JSON-safe analytical payload orchestrator bridging Python engines to the React UI."""
from __future__ import annotations

import base64
import math
from datetime import date, datetime
from typing import Any

import numpy as np
import pandas as pd

from config.settings import (
    APPETITE_PROFILE,
    BENCHMARK_PRESETS,
    PRESET_INDIAN_BANKS,
    AnalysisConfig,
)
from core.data_acquisition import FetchResult
from core.data_cleaning import CleanedDataset
from core.decision_engine import DEFAULT_PILLAR_WEIGHTS, PILLAR_LABELS, evaluate_investments
from core.econometrics import (
    adf_stationarity_table,
    fit_ardl_uecm,
    fit_koyck_dlm,
    fit_restricted_almon_dlm,
    fit_unrestricted_dlm,
    fit_var_analysis,
    johansen_and_vecm,
)
from core.feature_engineering import compute_drawdowns, compute_rolling_metrics
from core.garch_model import fit_garch11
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
from core.reporting import export_excel_report, export_pdf_report
from core.storage import list_analyses, load_analysis
from core.trading_strategies import run_all_strategies, walk_forward_validation


def _clean_json(obj: Any) -> Any:
    """Recursively sanitize numpy/pandas/NaN/Inf/date types into strict JSON-safe primitives."""
    if obj is None:
        return None
    if isinstance(obj, (bool, np.bool_)):
        return bool(obj)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        v = float(obj)
        return v if math.isfinite(v) else None
    if isinstance(obj, (pd.Timestamp, datetime, date)):
        return obj.isoformat()[:10] if isinstance(obj, date) and not isinstance(obj, datetime) else obj.isoformat()
    if isinstance(obj, pd.DataFrame):
        return df_to_records(obj)
    if isinstance(obj, pd.Series):
        return [_clean_json(x) for x in obj.tolist()]
    if isinstance(obj, np.ndarray):
        return [_clean_json(x) for x in obj.tolist()]
    if isinstance(obj, dict):
        return {str(k): _clean_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean_json(x) for x in obj]
    return obj


def df_to_records(df: pd.DataFrame, include_index: bool = False, index_name: str = "Index") -> list[dict[str, Any]]:
    if df is None or df.empty:
        return []
    work = df.copy()
    if include_index:
        idx_col = work.index.name or index_name
        work = work.reset_index().rename(columns={"index": idx_col})
    return [_clean_json(row) for row in work.to_dict(orient="records")]


def _downsample_sparkline(series: pd.Series, points: int = 45) -> list[float]:
    s = series.dropna().astype(float)
    if s.empty:
        return []
    if len(s) <= points:
        vals = s.tolist()
    else:
        idx = np.linspace(0, len(s) - 1, points, dtype=int)
        vals = s.iloc[idx].tolist()
    return [round(float(v), 4) for v in vals if math.isfinite(v)]


def _series_panel(df: pd.DataFrame, scale: float = 1.0) -> dict[str, Any]:
    if df is None or df.empty:
        return {"dates": [], "series": {}}
    clean = df.dropna(how="all")
    dates = [pd.Timestamp(d).strftime("%Y-%m-%d") for d in clean.index]
    series = {
        str(col): [_clean_json(v * scale if v is not None and np.isfinite(v) else None) for v in clean[col].tolist()]
        for col in clean.columns
    }
    return {"dates": dates, "series": series}


def build_full_payload(
    cfg: AnalysisConfig,
    fetch: FetchResult,
    cleaned: CleanedDataset,
    params: dict[str, Any],
    reports_cache: dict[str, Any] | None = None,
    loaded_snapshot_id: int | None = None,
    active_page: str = "Home",
) -> dict[str, Any]:
    """Assemble all analytical modules into a single JSON-safe payload for the React terminal."""
    rets = cleaned.simple_returns
    prices = cleaned.prices
    ppy = cfg.periods_per_year
    rf = cfg.risk_free_rate
    company_names = {t: fetch.metadata[t].name for t in fetch.valid_tickers if t in fetch.metadata}

    # --- 1. HOME ---
    quality_rows = []
    if not cleaned.quality_report.empty:
        for row in cleaned.quality_report.to_dict(orient="records"):
            t = str(row["Ticker"])
            sp = _downsample_sparkline(prices[t]) if t in prices.columns else []
            row_c = _clean_json(row)
            asset_returns = rets[t].dropna() if t in rets.columns else pd.Series(dtype=float)
            asset_prices = prices[t].dropna() if t in prices.columns else pd.Series(dtype=float)
            row_c["Ann. Volatility (%)"] = (
                _clean_json(float(asset_returns.std(ddof=1) * np.sqrt(ppy) * 100.0))
                if len(asset_returns) > 1 else None
            )
            drawdown = (asset_prices / asset_prices.cummax() - 1.0) * 100.0
            row_c["Max Drawdown (%)"] = _clean_json(float(drawdown.min())) if not drawdown.empty else None
            row_c["sparkline"] = sp
            quality_rows.append(row_c)

    bench_ret_pct = (
        ((cleaned.benchmark_prices.iloc[-1] / cleaned.benchmark_prices.iloc[0]) - 1.0) * 100.0
        if len(cleaned.benchmark_prices) >= 2
        else None
    )

    if not prices.empty:
        norm_df = prices / prices.iloc[0] * 100.0
        bench_col = f"{fetch.benchmark_ticker} (Bench)"
        if not cleaned.benchmark_prices.empty:
            b_norm = (cleaned.benchmark_prices.reindex(norm_df.index).ffill() / cleaned.benchmark_prices.iloc[0]) * 100.0
            norm_df[bench_col] = b_norm
        norm_panel = _series_panel(norm_df)
    else:
        norm_panel = {"dates": [], "series": {}}

    home_payload = {
        "valid_tickers": fetch.valid_tickers,
        "failed_tickers": fetch.failed_tickers,
        "warnings": cleaned.warnings,
        "fetched_at": fetch.fetched_at.strftime("%H:%M:%S"),
        "from_cache": fetch.from_cache,
        "common_start": cleaned.common_start.strftime("%Y-%m-%d") if cleaned.common_start else None,
        "common_end": cleaned.common_end.strftime("%Y-%m-%d") if cleaned.common_end else None,
        "common_obs": cleaned.common_obs,
        "sufficient_portfolio": cleaned.sufficient_portfolio,
        "benchmark_ticker": fetch.benchmark_ticker,
        "benchmark_name": fetch.benchmark_name,
        "benchmark_return_pct": _clean_json(bench_ret_pct),
        "quality_rows": quality_rows,
        "normalized_series": norm_panel,
    }

    # --- 2. PORTFOLIO ---
    p_params = params.get("portfolio", {})
    max_w_cap = float(p_params.get("max_weight_pct", float(APPETITE_PROFILE[cfg.risk_appetite]["max_single_weight"]) * 100.0)) / 100.0
    target_vol_cap = float(p_params.get("target_vol_pct", float(APPETITE_PROFILE[cfg.risk_appetite]["target_vol_cap"]) * 100.0)) / 100.0
    gp_ret = float(p_params.get("gp_target_ret_pct", 16.0)) / 100.0
    gp_vol = float(p_params.get("gp_max_vol_pct", 22.0)) / 100.0
    gp_w = float(p_params.get("gp_max_weight_pct", 40.0)) / 100.0
    gp_cvar = float(p_params.get("gp_max_cvar_pct", 3.5)) / 100.0
    regime_target = str(p_params.get("regime_target", "Portfolio"))

    if not rets.empty and len(rets.columns) >= 2:
        exp_df = exploratory_metrics(rets, rf=rf, periods_per_year=ppy, benchmark_returns=cleaned.benchmark_returns)
        corr, cov_ann = correlation_and_covariance(rets, periods_per_year=ppy)
        dd_df, _ = compute_drawdowns(rets)
        roll_win = max(min(ppy // 4, len(rets) // 3), 10)
        roll_ret, roll_vol = compute_rolling_metrics(rets, window=roll_win, periods_per_year=ppy)

        p_minvar = min_variance_portfolio(rets, rf=rf, periods_per_year=ppy, max_weight=max_w_cap)
        p_sharpe = max_sharpe_portfolio(rets, rf=rf, periods_per_year=ppy, max_weight=max_w_cap)
        p_maxret = max_return_constrained_portfolio(rets, target_ann_vol=target_vol_cap, rf=rf, periods_per_year=ppy, max_weight=max_w_cap)
        p_eq = equal_weight_portfolio(rets, rf=rf, periods_per_year=ppy)
        p_mr = mean_reversion_portfolio(prices, rets, rf=rf, periods_per_year=ppy, max_weight=max_w_cap)
        all_ports = [p_minvar, p_sharpe, p_maxret, p_eq, p_mr]

        comp_df, preferred_name, rationale = compare_portfolios(all_ports, risk_appetite=cfg.risk_appetite)
        ef_df = compute_efficient_frontier(rets, rf=rf, periods_per_year=ppy, n_points=30, max_weight=max_w_cap)
        mc_df = simulate_random_portfolios(rets, rf=rf, periods_per_year=ppy, n_portfolios=800)

        risk_reports = {}
        weights_by_port = {}
        for p in all_ports:
            rep = portfolio_risk_report(rets, p.weights, rf=rf, periods_per_year=ppy)
            risk_reports[p.name] = {
                "summary": _clean_json(rep["summary"]),
                "contributions": df_to_records(rep["contributions"].round(3)),
            }
            weights_by_port[p.name] = {
                str(t): round(float(w) * 100.0, 2) for t, w in p.weights.items()
            }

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

        if regime_target != "Portfolio" and regime_target in rets.columns:
            r_mk = rets[regime_target]
        else:
            r_mk = pd.Series(rets.values @ p_sharpe.weights.values, index=rets.index)
            regime_target = f"Portfolio ({p_sharpe.name})"
        mk = markov_regime_analysis(r_mk, periods_per_year=ppy)

        portfolio_payload = {
            "status": "ok",
            "params": {
                "max_weight_pct": round(max_w_cap * 100.0, 1),
                "target_vol_pct": round(target_vol_cap * 100.0, 1),
                "gp_target_ret_pct": round(gp_ret * 100.0, 1),
                "gp_max_vol_pct": round(gp_vol * 100.0, 1),
                "gp_max_weight_pct": round(gp_w * 100.0, 1),
                "gp_max_cvar_pct": round(gp_cvar * 100.0, 2),
                "regime_target": regime_target,
            },
            "exploratory": df_to_records(exp_df.round(3), include_index=True, index_name="Asset"),
            "correlation": {"labels": list(corr.columns), "matrix": _clean_json(corr.values)},
            "covariance": df_to_records(cov_ann.round(4), include_index=True, index_name="Asset"),
            "drawdowns": _series_panel(dd_df * 100.0),
            "rolling_window": roll_win,
            "rolling_vol": _series_panel(roll_vol.dropna() * 100.0),
            "rolling_ret": _series_panel(roll_ret.dropna() * 100.0),
            "comparison": df_to_records(comp_df),
            "preferred_name": preferred_name,
            "rationale": rationale,
            "weights_by_port": weights_by_port,
            "port_markers": [
                {
                    "name": p.name,
                    "vol": round(p.ann_vol * 100.0, 3),
                    "ret": round(p.ann_return * 100.0, 3),
                    "sharpe": round(p.sharpe, 3),
                }
                for p in all_ports
            ],
            "efficient_frontier": df_to_records(ef_df[["Volatility (%)", "Return (%)", "Sharpe"]].round(3)),
            "monte_carlo": {
                "vol": _clean_json(mc_df["Volatility (%)"].round(2).tolist()),
                "ret": _clean_json(mc_df["Return (%)"].round(2).tolist()),
                "sharpe": _clean_json(mc_df["Sharpe"].round(3).tolist()),
            },
            "risk_reports": risk_reports,
            "goal_programming": {
                "sharpe": round(gp_alloc.sharpe, 3),
                "ann_return_pct": round(gp_alloc.ann_return * 100.0, 2),
                "ann_vol_pct": round(gp_alloc.ann_vol * 100.0, 2),
                "audit": df_to_records(gp_res["goal_audit"]),
                "weights": [
                    {
                        "Ticker": str(t),
                        "Weight (%)": round(float(w) * 100.0, 2),
                        "Amount": round(float(w) * cfg.investment_amount, 0),
                    }
                    for t, w in gp_alloc.weights.items()
                ],
            },
            "markov": {
                "status": mk.get("status"),
                "reason": mk.get("reason"),
                "current_regime": mk.get("current_regime"),
                "next_step_probs": _clean_json(mk["next_step_probs"].to_dict()) if mk.get("status") == "ok" else {},
                "transition_matrix": {
                    "labels": mk["labels"],
                    "matrix": _clean_json(mk["transition_matrix"].values),
                } if mk.get("status") == "ok" else None,
                "regime_stats": df_to_records(mk["regime_stats"].round(2)) if mk.get("status") == "ok" else [],
            },
        }
    else:
        portfolio_payload = {"status": "insufficient_data", "reason": "Portfolio module requires at least 2 valid tickers."}

    # --- 3. ALGORITHMIC TRADING ---
    t_params = params.get("trading", {})
    valid_cols = list(prices.columns)
    t_ticker = str(t_params.get("ticker", valid_cols[0] if valid_cols else ""))
    if t_ticker not in valid_cols and valid_cols:
        t_ticker = valid_cols[0]
    t_mode = str(t_params.get("mode", "long_only"))
    cost_bps = float(t_params.get("cost_bps", 10.0))
    slip_bps = float(t_params.get("slippage_bps", 5.0))
    sma_fast = int(t_params.get("sma_fast", 20))
    sma_slow = int(t_params.get("sma_slow", 50))
    rsi_low = float(t_params.get("rsi_low", 30.0))
    rsi_high = float(t_params.get("rsi_high", 70.0))
    z_entry = float(t_params.get("z_entry", 1.5))
    wf_splits = int(t_params.get("wf_splits", 4))
    g_dist = str(t_params.get("garch_dist", "normal"))
    g_horizon = int(t_params.get("garch_horizon", 10))

    if valid_cols:
        close_s = prices[t_ticker]
        vol_s = cleaned.volumes[t_ticker] if t_ticker in cleaned.volumes.columns else None
        algo_b = run_all_strategies(
            close=close_s,
            volume=vol_s,
            mode=t_mode,  # type: ignore[arg-type]
            periods_per_year=ppy,
            rf=rf,
            cost_bps=cost_bps,
            slippage_bps=slip_bps,
            sma_fast=sma_fast,
            sma_slow=sma_slow,
            rsi_low=rsi_low,
            rsi_high=rsi_high,
            z_entry=z_entry,
        )
        best_strat = algo_b["best_strategy"]
        eq_df = pd.DataFrame({k: v.series["Equity"] for k, v in algo_b["results"].items()})
        ind_df = algo_b["indicators"]
        bh_res = algo_b["results"]["Buy & Hold (Benchmark)"]

        signals_by_strat = {}
        for sname, sres in algo_b["results"].items():
            if sname == "Buy & Hold (Benchmark)":
                continue
            buys = sres.signals[sres.signals["BuySignal"]]
            sells = sres.signals[sres.signals["SellSignal"]]
            signals_by_strat[sname] = {
                "buy_dates": [pd.Timestamp(d).strftime("%Y-%m-%d") for d in buys.index],
                "buy_prices": _clean_json(buys["Close"].round(2).tolist()),
                "sell_dates": [pd.Timestamp(d).strftime("%Y-%m-%d") for d in sells.index],
                "sell_prices": _clean_json(sells["Close"].round(2).tolist()),
                "drawdown": _clean_json((sres.series["Drawdown"] * 100.0).round(2).tolist()),
            }

        wf = walk_forward_validation(
            close=close_s,
            volume=vol_s,
            mode=t_mode,  # type: ignore[arg-type]
            periods_per_year=ppy,
            rf=rf,
            cost_bps=cost_bps,
            slippage_bps=slip_bps,
            n_splits=wf_splits,
            sma_fast=sma_fast,
            sma_slow=sma_slow,
        )
        garch_t = fit_garch11(rets[t_ticker], periods_per_year=ppy, dist=g_dist, forecast_horizon=g_horizon) if t_ticker in rets.columns else {"status": "insufficient_data"}

        trading_payload = {
            "status": "ok",
            "params": {
                "ticker": t_ticker,
                "mode": t_mode,
                "cost_bps": cost_bps,
                "slippage_bps": slip_bps,
                "sma_fast": sma_fast,
                "sma_slow": sma_slow,
                "rsi_low": rsi_low,
                "rsi_high": rsi_high,
                "z_entry": z_entry,
                "wf_splits": wf_splits,
                "garch_dist": g_dist,
                "garch_horizon": g_horizon,
            },
            "best_strategy": best_strat,
            "best_stats": {
                "ann_return": round(algo_b["results"][best_strat].ann_return, 2),
                "cum_return": round(algo_b["results"][best_strat].cum_return, 2),
                "sharpe": round(algo_b["results"][best_strat].sharpe, 3),
                "max_drawdown": round(algo_b["results"][best_strat].max_drawdown, 2),
                "win_rate": round(algo_b["results"][best_strat].trade_win_rate, 1),
                "n_trades": algo_b["results"][best_strat].n_trades,
                "bh_sharpe": round(bh_res.sharpe, 3),
                "bh_max_dd": round(bh_res.max_drawdown, 2),
            },
            "summary": df_to_records(algo_b["summary"]),
            "equity_curves": _series_panel(eq_df),
            "price_dates": [pd.Timestamp(d).strftime("%Y-%m-%d") for d in bh_res.series.index],
            "close": _clean_json(bh_res.series["Close"].round(2).tolist()),
            "sma_fast_line": _clean_json(ind_df["SMA_fast"].reindex(bh_res.series.index).round(2).tolist()),
            "sma_slow_line": _clean_json(ind_df["SMA_slow"].reindex(bh_res.series.index).round(2).tolist()),
            "sma_12_line": _clean_json(ind_df["SMA_12"].reindex(bh_res.series.index).round(2).tolist()),
            "sma_26_line": _clean_json(ind_df["SMA_26"].reindex(bh_res.series.index).round(2).tolist()),
            "bh_drawdown": _clean_json((bh_res.series["Drawdown"] * 100.0).round(2).tolist()),
            "signals_by_strat": signals_by_strat,
            "walk_forward": {
                "status": wf.get("status"),
                "reason": wf.get("reason"),
                "oos_cum_return": _clean_json(wf.get("oos_cum_return")),
                "bh_cum_return": _clean_json(wf.get("bh_cum_return")),
                "oos_sharpe": _clean_json(wf.get("oos_sharpe")),
                "bh_sharpe": _clean_json(wf.get("bh_sharpe")),
                "avg_train_sharpe": _clean_json(wf.get("avg_train_sharpe")),
                "sharpe_decay": _clean_json(wf.get("sharpe_decay")),
                "folds": df_to_records(wf["folds"]) if wf.get("status") == "ok" else [],
                "equity_curve": _series_panel(wf["equity_curve"]) if wf.get("status") == "ok" else {"dates": [], "series": {}},
            },
            "garch": {
                "status": garch_t.get("status"),
                "reason": garch_t.get("reason"),
                "latest_cond_vol_ann": _clean_json(garch_t.get("latest_cond_vol_ann")),
                "unconditional_vol_ann": _clean_json(garch_t.get("unconditional_vol_ann")),
                "persistence": _clean_json(garch_t.get("persistence")),
                "alpha1": _clean_json(garch_t.get("alpha1")),
                "beta1": _clean_json(garch_t.get("beta1")),
                "vol_percentile": _clean_json(garch_t.get("vol_percentile")),
                "regime": garch_t.get("regime"),
                "aic": _clean_json(garch_t.get("aic")),
                "bic": _clean_json(garch_t.get("bic")),
                "lb_sq_pvalue": _clean_json(garch_t.get("lb_sq_pvalue")),
                "cond_vol_panel": _series_panel(garch_t["cond_vol_series"].to_frame("GARCH(1,1) Vol (%)")) if garch_t.get("status") == "ok" else {"dates": [], "series": {}},
                "params_table": df_to_records(garch_t["params_table"].round(5)) if garch_t.get("status") == "ok" else [],
                "forecast": [
                    {"Horizon": str(idx), "Forecast Vol (%)": round(float(val), 2)}
                    for idx, val in garch_t["forecast_vol_ann"].items()
                ] if garch_t.get("status") == "ok" else [],
            },
        }
    else:
        trading_payload = {"status": "insufficient_data"}

    # --- 4. ECONOMETRICS ---
    e_params = params.get("econometrics", {})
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
        dep_var = str(e_params.get("dep_var", list(rets.columns)[0]))
        if dep_var not in rets.columns:
            dep_var = list(rets.columns)[0]
        indep_cands = [c for c in all_ecols if c != dep_var]
        default_indep = indep_cands[-1] if "Benchmark" in indep_cands else (indep_cands[0] if indep_cands else dep_var)
        indep_var = str(e_params.get("indep_var", default_indep))
        if indep_var not in indep_cands and indep_cands:
            indep_var = default_indep
        max_lags = int(e_params.get("max_lags", 4))
        ic_choice = str(e_params.get("ic", "aic"))
        irf_h = int(e_params.get("irf_horizon", 10))

        adf_df = adf_stationarity_table(log_p)
        u_dlm = fit_unrestricted_dlm(rets_e[dep_var], rets_e[indep_var], max_lags=max_lags) if indep_var in rets_e.columns and indep_var != dep_var else {"status": "na"}
        r_dlm = fit_restricted_almon_dlm(rets_e[dep_var], rets_e[indep_var], max_lags=max_lags, poly_degree=2) if indep_var in rets_e.columns and indep_var != dep_var else {"status": "na"}
        k_dlm = fit_koyck_dlm(rets_e[dep_var], rets_e[indep_var]) if indep_var in rets_e.columns and indep_var != dep_var else {"status": "na"}

        exog_cols = [c for c in all_ecols if c != dep_var][:3]
        ardl_res = fit_ardl_uecm(log_p[dep_var], log_p[exog_cols], maxlag=min(max_lags, 4), maxorder=min(max_lags, 3), ic="aic" if ic_choice != "bic" else "bic") if exog_cols else {"status": "na"}

        lag_comp = []
        if u_dlm.get("status") == "ok" and r_dlm.get("status") == "ok" and k_dlm.get("status") == "ok":
            for mname, obj in [("Unrestricted DLM", u_dlm), ("Restricted Almon DLM", r_dlm), ("Koyck DLM", k_dlm)]:
                lag_comp.append({
                    "Model": mname,
                    "Short-Run Coef": _clean_json(round(obj["short_run"], 4)),
                    "Long-Run Coef": _clean_json(round(obj["long_run"], 4) if np.isfinite(obj["long_run"]) else None),
                    "Mean Lag": _clean_json(round(obj["mean_lag"], 2) if np.isfinite(obj["mean_lag"]) else None),
                    "Median Lag": _clean_json(round(obj["median_lag"], 2) if np.isfinite(obj["median_lag"]) else None),
                    "Weighted Lag": _clean_json(round(obj["weighted_lag"], 2) if np.isfinite(obj["weighted_lag"]) else None),
                })

        var_res = fit_var_analysis(rets, maxlags=max_lags, ic=ic_choice, irf_horizon=irf_h) if len(rets.columns) >= 2 else {"status": "na"}
        vecm_res = johansen_and_vecm(np.log(prices), det_order=0, k_ar_diff=max(1, min(max_lags - 1, 3))) if len(prices.columns) >= 2 else {"status": "na"}

        # Cross-asset GARCH
        garch_rows = []
        garch_panel_df = {}
        for t in rets.columns:
            g = fit_garch11(rets[t], periods_per_year=ppy)
            if g.get("status") == "ok":
                garch_panel_df[t] = g["cond_vol_series"]
                garch_rows.append({
                    "Ticker": t,
                    "Latest Vol (%)": round(g["latest_cond_vol_ann"], 2),
                    "Uncond Vol (%)": round(g["unconditional_vol_ann"], 2),
                    "Omega": round(g["omega"], 5),
                    "Alpha[1]": round(g["alpha1"], 4),
                    "Beta[1]": round(g["beta1"], 4),
                    "Persistence": round(g["persistence"], 4),
                    "Vol Pct": round(g["vol_percentile"], 1),
                    "Regime": g["regime"],
                    "AIC": round(g["aic"], 1),
                    "BIC": round(g["bic"], 1),
                })

        diag_rows = []
        for label, obj in [
            (f"Unrestricted DLM ({indep_var}->{dep_var})", u_dlm),
            (f"Restricted Almon DLM ({indep_var}->{dep_var})", r_dlm),
            (f"Koyck DLM ({indep_var}->{dep_var})", k_dlm),
            (f"ARDL / UECM (log {dep_var})", ardl_res),
        ]:
            if obj.get("status") == "ok":
                d = obj["diagnostics"]
                diag_rows.append({
                    "Model": label,
                    "AIC": _clean_json(round(d.get("aic", np.nan), 2)),
                    "BIC": _clean_json(round(d.get("bic", np.nan), 2)),
                    "R-squared": _clean_json(round(d.get("r2", np.nan), 4)),
                    "Ljung-Box p": _clean_json(round(d.get("lb_pvalue", np.nan), 4)),
                    "Jarque-Bera p": _clean_json(round(d.get("jb_pvalue", np.nan), 4)),
                    "Breusch-Pagan p": _clean_json(round(d.get("bp_pvalue", np.nan), 4)),
                    "Max VIF": _clean_json(round(d.get("max_vif", np.nan), 2)),
                })
        if var_res.get("status") == "ok":
            vd = var_res["diagnostics"]
            diag_rows.append({
                "Model": f"VAR({var_res['k_ar']}) System",
                "AIC": _clean_json(round(vd["aic"], 2)),
                "BIC": _clean_json(round(vd["bic"], 2)),
                "R-squared": None,
                "Ljung-Box p": _clean_json(round(vd["whiteness_pvalue"], 4) if np.isfinite(vd["whiteness_pvalue"]) else None),
                "Jarque-Bera p": _clean_json(round(vd["normality_pvalue"], 4) if np.isfinite(vd["normality_pvalue"]) else None),
                "Breusch-Pagan p": None,
                "Max VIF": None,
            })

        econometrics_payload = {
            "status": "ok",
            "params": {
                "dep_var": dep_var,
                "indep_var": indep_var,
                "max_lags": max_lags,
                "ic": ic_choice,
                "irf_horizon": irf_h,
                "asset_options": list(rets.columns),
                "exog_options": all_ecols,
            },
            "adf": df_to_records(adf_df),
            "almon": {
                "status": r_dlm.get("status"),
                "coef_table": df_to_records(r_dlm["coef_table"].round(5)) if r_dlm.get("status") == "ok" else [],
                "f_stat": _clean_json(r_dlm.get("f_stat_vs_unrestricted")),
                "f_pvalue": _clean_json(r_dlm.get("f_pvalue")),
                "restriction_valid": r_dlm.get("restriction_valid"),
            },
            "koyck": {
                "status": k_dlm.get("status"),
                "lambda": _clean_json(k_dlm.get("lambda")),
                "valid_decay": k_dlm.get("valid_decay"),
                "mean_lag": _clean_json(k_dlm.get("mean_lag")),
                "median_lag": _clean_json(k_dlm.get("median_lag")),
                "short_run": _clean_json(k_dlm.get("short_run")),
                "b0_pvalue": _clean_json(k_dlm.get("b0_pvalue")),
                "long_run": _clean_json(k_dlm.get("long_run")),
                "dw": _clean_json(k_dlm["diagnostics"]["dw"]) if k_dlm.get("status") == "ok" else None,
                "weights": [
                    {"Lag": str(idx), "Weight": _clean_json(round(float(val), 5))}
                    for idx, val in k_dlm["geometric_weights"].items()
                ] if k_dlm.get("status") == "ok" else [],
            },
            "lag_comparison": lag_comp,
            "ardl": {
                "status": ardl_res.get("status"),
                "reason": ardl_res.get("reason"),
                "exog_cols": exog_cols,
                "order": ardl_res.get("order"),
                "n_obs": ardl_res.get("n_obs"),
                "i2_warning": ardl_res.get("i2_warning", []),
                "ect": _clean_json(ardl_res.get("ect")),
                "ect_pvalue": _clean_json(ardl_res.get("ect_pvalue")),
                "half_life_bars": _clean_json(ardl_res.get("half_life_bars")),
                "bounds_F": _clean_json(ardl_res.get("bounds_F")),
                "bounds_I0_95": _clean_json(ardl_res.get("bounds_I0_95")),
                "bounds_I1_95": _clean_json(ardl_res.get("bounds_I1_95")),
                "bounds_verdict": ardl_res.get("bounds_verdict"),
                "long_run": df_to_records(ardl_res["long_run_df"]) if ardl_res.get("status") == "ok" else [],
                "short_run": df_to_records(ardl_res["short_run_df"]) if ardl_res.get("status") == "ok" else [],
            },
            "var": {
                "status": var_res.get("status"),
                "reason": var_res.get("reason"),
                "k_ar": var_res.get("k_ar"),
                "is_stable": var_res.get("is_stable"),
                "max_modulus": _clean_json(var_res.get("max_eigenvalue_modulus")),
                "aic": _clean_json(var_res["diagnostics"]["aic"]) if var_res.get("status") == "ok" else None,
                "bic": _clean_json(var_res["diagnostics"]["bic"]) if var_res.get("status") == "ok" else None,
                "whiteness_p": _clean_json(var_res["diagnostics"]["whiteness_pvalue"]) if var_res.get("status") == "ok" else None,
                "variables": var_res.get("variables", []),
                "lag_selection": df_to_records(var_res["lag_selection"].round(4), include_index=True, index_name="Lag") if var_res.get("status") == "ok" else [],
                "granger_matrix": _clean_json(var_res["granger_matrix"].values) if var_res.get("status") == "ok" else None,
                "orth_irfs": _clean_json(var_res["orth_irfs"]) if var_res.get("status") == "ok" else None,
                "fevd_decomp": _clean_json(var_res["fevd_decomp"]) if var_res.get("status") == "ok" else None,
            },
            "vecm": {
                "status": vecm_res.get("status"),
                "reason": vecm_res.get("reason"),
                "coint_rank": vecm_res.get("coint_rank"),
                "johansen_table": df_to_records(vecm_res["johansen_table"]) if "johansen_table" in vecm_res else [],
                "beta": df_to_records(vecm_res["beta_df"], include_index=True, index_name="Asset") if vecm_res.get("status") == "ok" else [],
                "alpha": df_to_records(vecm_res["alpha_df"], include_index=True, index_name="Asset") if vecm_res.get("status") == "ok" else [],
            },
            "garch_table": garch_rows,
            "garch_panel": _series_panel(pd.DataFrame(garch_panel_df)) if garch_panel_df else {"dates": [], "series": {}},
            "diagnostics_table": diag_rows,
        }
    else:
        econometrics_payload = {"status": "insufficient_data"}

    # --- 5. DECISION ENGINE ---
    dec_bundle = evaluate_investments(
        prices=prices,
        volumes=cleaned.volumes,
        returns=rets,
        benchmark_returns=cleaned.benchmark_returns,
        company_names=company_names,
        rf=rf,
        periods_per_year=ppy,
        horizon_years=cfg.horizon_years,
        risk_appetite=cfg.risk_appetite,
        investment_amount=cfg.investment_amount,
        min_observations=cfg.min_observations,
    )

    decisions_json = []
    for d in dec_bundle["decisions"]:
        decisions_json.append({
            "ticker": d.ticker,
            "company_name": d.company_name,
            "overall_score": _clean_json(d.overall_score),
            "risk_score": _clean_json(d.risk_score),
            "return_potential": d.return_potential,
            "portfolio_suitability": d.portfolio_suitability,
            "suggested_weight_pct": _clean_json(d.suggested_weight_pct),
            "suggested_amount": _clean_json(d.suggested_amount),
            "horizon_suitability": d.horizon_suitability,
            "classification": d.classification,
            "disagreement_flag": d.disagreement_flag,
            "disagreement_summary": d.disagreement_summary,
            "pillar_scores": _clean_json(d.pillar_scores),
            "pillar_contributions": _clean_json(d.pillar_contributions),
            "key_metrics": _clean_json(d.key_metrics),
            "what_models_found": d.what_models_found,
            "influencing_metrics": d.influencing_metrics,
            "score_explanation": d.score_explanation,
            "invalidation_risks": d.invalidation_risks,
            "appetite_sensitivity": df_to_records(d.appetite_sensitivity),
        })

    decision_payload = {
        "status": dec_bundle["status"],
        "pillar_labels": PILLAR_LABELS,
        "default_weights": DEFAULT_PILLAR_WEIGHTS,
        "risk_score_caps": {k: float(v["risk_score_cap"]) for k, v in APPETITE_PROFILE.items()},
        "decisions": decisions_json,
    }

    # --- 6. REPORTS & SQLITE ---
    saved_df = list_analyses()
    loaded_snap = load_analysis(loaded_snapshot_id) if loaded_snapshot_id is not None else None
    reports_payload = {
        "saved_snapshots": df_to_records(saved_df),
        "loaded_snapshot": {
            "id": loaded_snap["id"],
            "label": loaded_snap["label"],
            "created_at": loaded_snap["created_at"],
            "summary": df_to_records(loaded_snap["summary_df"]),
        } if loaded_snap else None,
        "files_ready": bool(reports_cache and reports_cache.get("xlsx_b64") and reports_cache.get("pdf_b64")),
        "filename_ts": reports_cache.get("ts") if reports_cache else None,
        "xlsx_b64": reports_cache.get("xlsx_b64") if reports_cache else None,
        "pdf_b64": reports_cache.get("pdf_b64") if reports_cache else None,
    }

    return {
        "active_page": active_page,
        "config": {
            **cfg.to_dict(),
            "periods_per_year": ppy,
            "preset_banks": PRESET_INDIAN_BANKS,
            "benchmark_presets": BENCHMARK_PRESETS,
            "appetite_profiles": APPETITE_PROFILE,
        },
        "home": home_payload,
        "portfolio": portfolio_payload,
        "trading": trading_payload,
        "econometrics": econometrics_payload,
        "decision": decision_payload,
        "reports": reports_payload,
    }


def generate_report_exports(
    cfg: AnalysisConfig,
    cleaned: CleanedDataset,
    dec_bundle: dict[str, Any],
    params: dict[str, Any] | None = None,
) -> dict[str, str]:
    """Build Excel & PDF byte payloads encoded as base64 for browser download."""
    rets = cleaned.simple_returns
    ppy = cfg.periods_per_year
    rf = cfg.risk_free_rate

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

    bundle = {
        "config": cfg,
        "cleaned": cleaned,
        "dec_bundle": dec_bundle,
        "params": params or {},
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

    xlsx_bytes = export_excel_report(bundle)
    pdf_bytes = export_pdf_report(bundle)
    return {
        "ts": datetime.now().strftime("%Y%m%d_%H%M%S"),
        "xlsx_b64": base64.b64encode(xlsx_bytes).decode("ascii"),
        "pdf_b64": base64.b64encode(pdf_bytes).decode("ascii"),
    }
