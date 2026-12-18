"""Dynamic, model-driven Investment Decision Engine (zero hardcoded ticker bias)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from config.settings import APPETITE_PROFILE, HorizonType, RiskAppetiteType
from core.econometrics import fit_ardl_uecm, fit_var_analysis
from core.portfolio_optimization import (
    exploratory_metrics,
    goal_programming_allocation,
    markov_regime_analysis,
    max_return_constrained_portfolio,
    max_sharpe_portfolio,
    min_variance_portfolio,
    portfolio_risk_report,
)
from core.trading_strategies import run_all_strategies, walk_forward_validation

DEFAULT_PILLAR_WEIGHTS: dict[RiskAppetiteType, dict[str, float]] = {
    "Conservative": {
        "risk_adjusted": 0.20,
        "portfolio_div": 0.25,
        "downside_garch": 0.35,
        "algo_walkforward": 0.08,
        "econometric_regime": 0.12,
    },
    "Moderate": {
        "risk_adjusted": 0.28,
        "portfolio_div": 0.20,
        "downside_garch": 0.22,
        "algo_walkforward": 0.15,
        "econometric_regime": 0.15,
    },
    "Aggressive": {
        "risk_adjusted": 0.35,
        "portfolio_div": 0.18,
        "downside_garch": 0.10,
        "algo_walkforward": 0.25,
        "econometric_regime": 0.12,
    },
}

PILLAR_LABELS: dict[str, str] = {
    "risk_adjusted": "Risk-Adjusted Return",
    "portfolio_div": "Portfolio & Diversification",
    "downside_garch": "Downside Risk (Volatility, Drawdown & CVaR)",
    "algo_walkforward": "Algo Walk-Forward & Signals",
    "econometric_regime": "Econometric & Regime Health",
}


@dataclass
class StockDecision:
    ticker: str
    company_name: str
    overall_score: float | None
    risk_score: float | None
    return_potential: str
    portfolio_suitability: str
    suggested_weight_pct: float
    suggested_amount: float
    horizon_suitability: str
    classification: str  # Aligned, Models Disagree, Risk Cap Exceeded, INSUFFICIENT DATA
    disagreement_flag: bool
    disagreement_summary: str
    pillar_scores: dict[str, float] = field(default_factory=dict)
    pillar_contributions: dict[str, float] = field(default_factory=dict)
    key_metrics: dict[str, Any] = field(default_factory=dict)
    what_models_found: list[str] = field(default_factory=list)
    influencing_metrics: list[str] = field(default_factory=list)
    score_explanation: str = ""
    invalidation_risks: list[str] = field(default_factory=list)
    appetite_sensitivity: pd.DataFrame = field(default_factory=pd.DataFrame)


def normalize_weights(raw_weights: dict[str, float]) -> dict[str, float]:
    """Ensure transparent pillar weights sum strictly to 1.0."""
    keys = list(PILLAR_LABELS.keys())
    vals = np.array([max(0.0, float(raw_weights.get(k, 0.0))) for k in keys], dtype=float)
    total = float(vals.sum())
    if total <= 1e-12:
        vals = np.full(len(keys), 1.0 / len(keys))
    else:
        vals = vals / total
    return {k: float(v) for k, v in zip(keys, vals)}


def _piecewise_score(val: float, xp: list[float], fp: list[float]) -> float:
    """Map an analytical metric onto [0, 100] via transparent piecewise-linear anchors."""
    if not np.isfinite(val):
        return 50.0
    return float(np.clip(np.interp(val, xp, fp), 0.0, 100.0))


def _horizon_slice(df: pd.DataFrame, horizon_years: HorizonType, periods_per_year: int) -> pd.DataFrame:
    """Slice trailing horizon window when 1-Year horizon is chosen (with minimum guard)."""
    if horizon_years == 1:
        bars = max(periods_per_year, 60)
        if len(df) > bars:
            return df.iloc[-bars:]
    return df


def _evaluate_single_appetite(
    ticker: str,
    raw_signals: dict[str, Any],
    appetite: RiskAppetiteType,
    horizon_years: HorizonType,
    investment_amount: float,
    custom_weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Compute pillar scores, composite score, risk score, and model alignment status for a specific risk appetite."""
    weights = normalize_weights(custom_weights if custom_weights is not None else DEFAULT_PILLAR_WEIGHTS[appetite])
    p = raw_signals["pillars"]

    pillar_contribs = {k: p[k] * weights[k] for k in PILLAR_LABELS}
    overall_score = float(sum(pillar_contribs.values()))
    risk_score = float(np.clip(100.0 - p["downside_garch"], 0.0, 100.0))

    # Disagreement detection across analytical lenses
    vals = np.array([p[k] for k in PILLAR_LABELS], dtype=float)
    w_arr = np.array([weights[k] for k in PILLAR_LABELS], dtype=float)
    weighted_std = float(np.sqrt(np.sum(w_arr * (vals - overall_score) ** 2)))
    spread = float(vals.max() - vals.min())

    bullish = [PILLAR_LABELS[k] for k in PILLAR_LABELS if p[k] >= 65.0]
    cautious = [PILLAR_LABELS[k] for k in PILLAR_LABELS if p[k] <= 42.0]
    disagreement = (weighted_std >= 18.0) or (spread >= 40.0 and len(bullish) > 0 and len(cautious) > 0)

    if disagreement:
        dis_msg = (
            f"Models disagree (spread {spread:.0f} pts, weighted dispersion {weighted_std:.1f}): "
            f"constructive on {', '.join(bullish) if bullish else 'none'}, "
            f"cautious on {', '.join(cautious) if cautious else 'none'}."
        )
    else:
        dis_msg = "Analytical modules are broadly aligned."

    risk_cap = float(APPETITE_PROFILE[appetite]["risk_score_cap"])
    if disagreement:
        classification = "Models Disagree"
    elif risk_score > risk_cap:
        classification = "Risk Cap Exceeded"
    else:
        classification = "Aligned"

    suggested_w = float(raw_signals["weights_by_appetite"][appetite])
    suggested_amt = float(investment_amount * suggested_w)

    return {
        "weights": weights,
        "pillar_contribs": pillar_contribs,
        "overall_score": overall_score,
        "risk_score": risk_score,
        "disagreement": disagreement,
        "disagreement_summary": dis_msg,
        "classification": classification,
        "suggested_weight_pct": suggested_w * 100.0,
        "suggested_amount": suggested_amt,
    }


def evaluate_investments(
    prices: pd.DataFrame,
    volumes: pd.DataFrame,
    returns: pd.DataFrame,
    benchmark_returns: pd.Series,
    company_names: dict[str, str],
    rf: float = 0.065,
    periods_per_year: int = 252,
    horizon_years: HorizonType = 5,
    risk_appetite: RiskAppetiteType = "Moderate",
    investment_amount: float = 1_000_000.0,
    min_observations: int = 60,
    custom_pillar_weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """
    Synthesise Portfolio Optimisation (Module 3), Algorithmic Trading (Module 4),
    and Econometrics (Module 5) into transparent, reproducible investment recommendations.
    """
    tickers = list(returns.columns)
    eval_returns = _horizon_slice(returns, horizon_years, periods_per_year)
    eval_prices = prices.reindex(eval_returns.index).ffill()
    eval_bench = benchmark_returns.reindex(eval_returns.index).dropna() if not benchmark_returns.empty else pd.Series(dtype=float)

    if len(eval_returns) < min_observations or len(tickers) == 0:
        decisions = [
            StockDecision(
                ticker=t,
                company_name=company_names.get(t, t),
                overall_score=None,
                risk_score=None,
                return_potential="Insufficient Data",
                portfolio_suitability="Insufficient Data",
                suggested_weight_pct=0.0,
                suggested_amount=0.0,
                horizon_suitability="Insufficient Data",
                classification="INSUFFICIENT DATA",
                disagreement_flag=False,
                disagreement_summary=f"Requires at least {min_observations} return bars (received {len(eval_returns)}).",
                what_models_found=[f"Available sample has {len(eval_returns)} bars, below the {min_observations}-bar threshold."],
                score_explanation="No score computed because sample size is below minimum statistical threshold.",
                invalidation_risks=["Extend the historical date range or switch to a higher-frequency series."],
            )
            for t in tickers
        ]
        return {
            "status": "insufficient_data",
            "decisions": decisions,
            "summary_table": pd.DataFrame([{"Ticker": d.ticker, "Company": d.company_name, "Model Status": d.classification} for d in decisions]),
            "weights_used": normalize_weights(custom_pillar_weights or DEFAULT_PILLAR_WEIGHTS[risk_appetite]),
        }

    # --- Module 3: Exploratory, Optimisation across all 3 risk appetites, and Risk Contribution ---
    exp_metrics = exploratory_metrics(eval_returns, rf=rf, periods_per_year=periods_per_year, benchmark_returns=eval_bench)
    corr_mat = eval_returns.corr()

    if len(tickers) >= 2:
        alloc_cons = min_variance_portfolio(eval_returns, rf=rf, periods_per_year=periods_per_year, max_weight=0.45)
        alloc_mod = max_sharpe_portfolio(eval_returns, rf=rf, periods_per_year=periods_per_year, max_weight=0.50)
        alloc_agg = max_return_constrained_portfolio(
            eval_returns,
            target_ann_vol=float(APPETITE_PROFILE["Aggressive"]["target_vol_cap"]),
            rf=rf,
            periods_per_year=periods_per_year,
            max_weight=0.65,
        )
        goal_mod = goal_programming_allocation(
            eval_returns,
            rf=rf,
            periods_per_year=periods_per_year,
            risk_appetite=risk_appetite,
        )["allocation"]
    else:
        single_w = pd.Series([1.0], index=tickers)
        alloc_cons = alloc_mod = alloc_agg = goal_mod = type("S", (), {"weights": single_w})()

    weights_by_appetite = {
        "Conservative": alloc_cons.weights,
        "Moderate": 0.5 * alloc_mod.weights + 0.5 * goal_mod.weights,
        "Aggressive": alloc_agg.weights,
    }
    risk_rep = portfolio_risk_report(eval_returns, weights_by_appetite[risk_appetite], rf=rf, periods_per_year=periods_per_year)
    rc_df = risk_rep["contributions"].set_index("Asset")

    # --- Module 5: System VAR on returns (multi-asset FEVD spillover independence) ---
    var_sys = fit_var_analysis(eval_returns, maxlags=5, ic="aic", irf_horizon=10) if len(tickers) >= 2 else {"status": "na"}
    own_fevd_share: dict[str, float] = {}
    if var_sys.get("status") == "ok":
        decomp = var_sys["fevd_decomp"]
        for idx, t in enumerate(var_sys["variables"]):
            # 10-step-ahead share of forecast variance explained by own shocks
            own_fevd_share[t] = float(decomp[idx, -1, idx] * 100.0)

    decisions: list[StockDecision] = []

    for idx_t, t in enumerate(tickers):
        cname = company_names.get(t, t)
        m = exp_metrics.loc[t]
        ann_ret = float(m["Annualised Return (%)"])
        ann_vol = float(m["Annualised Volatility (%)"])
        sharpe = float(m["Sharpe Ratio"])
        sortino = float(m["Sortino Ratio"])
        mdd = float(m["Max Drawdown (%)"])
        cvar95 = float(m["Hist. CVaR 95% (%)"])

        bench_ann_ret = float(((1.0 + eval_bench).prod() ** (periods_per_year / max(len(eval_bench), 1)) - 1.0) * 100.0) if not eval_bench.empty else rf * 100.0
        excess_vs_bench = ann_ret - bench_ann_ret

        # Pillar 1: Risk-Adjusted Return (0-100)
        s_sharpe = _piecewise_score(sharpe, [-0.5, 0.0, 0.5, 1.0, 1.5, 2.5], [10.0, 35.0, 55.0, 74.0, 88.0, 98.0])
        s_sortino = _piecewise_score(sortino, [-0.5, 0.0, 0.8, 1.5, 2.5], [12.0, 36.0, 60.0, 80.0, 96.0])
        s_alpha = _piecewise_score(excess_vs_bench, [-20.0, -5.0, 0.0, 5.0, 15.0], [15.0, 35.0, 50.0, 72.0, 92.0])
        p_risk_adj = 0.45 * s_sharpe + 0.35 * s_sortino + 0.20 * s_alpha

        # Pillar 2: Portfolio & Diversification Benefit (0-100)
        opt_w = float(weights_by_appetite[risk_appetite].get(t, 0.0))
        avg_corr = float(corr_mat[t].drop(labels=[t]).mean()) if len(tickers) > 1 else 1.0
        div_benefit = 1.0 - max(0.0, avg_corr)
        s_weight = _piecewise_score(opt_w * 100.0, [0.0, 5.0, 15.0, 30.0, 45.0], [28.0, 45.0, 66.0, 84.0, 95.0])
        s_corr = _piecewise_score(div_benefit, [0.05, 0.25, 0.45, 0.70, 0.90], [20.0, 42.0, 65.0, 85.0, 95.0])
        risk_share = float(rc_df.loc[t, "Risk Share (%)"]) if t in rc_df.index else opt_w * 100.0
        eff_ratio = (opt_w * 100.0) / max(risk_share, 1.0)
        s_rc = _piecewise_score(eff_ratio, [0.5, 0.85, 1.0, 1.2, 1.5], [25.0, 48.0, 62.0, 78.0, 92.0])
        p_portfolio = 0.45 * s_weight + 0.35 * s_corr + 0.20 * s_rc

        # Pillar 3: Downside Risk (0-100; higher = safer). GARCH is optional and
        # deliberately excluded from the base recommendation score.
        s_vol = _piecewise_score(ann_vol, [12.0, 20.0, 28.0, 38.0, 55.0], [92.0, 75.0, 55.0, 34.0, 12.0])
        s_mdd = _piecewise_score(abs(mdd), [10.0, 20.0, 32.0, 45.0, 65.0], [94.0, 74.0, 52.0, 30.0, 10.0])
        s_cvar = _piecewise_score(abs(cvar95), [1.5, 3.0, 4.5, 6.5, 9.0], [90.0, 72.0, 52.0, 30.0, 12.0])
        p_downside = 0.35 * s_vol + 0.35 * s_mdd + 0.30 * s_cvar

        # Pillar 4: Algorithmic Trading & Walk-Forward Validation (0-100)
        vol_series = volumes[t] if t in volumes.columns else None
        algo_bundle = run_all_strategies(
            eval_prices[t],
            vol_series.reindex(eval_prices.index) if vol_series is not None else None,
            mode="long_only",
            periods_per_year=periods_per_year,
            rf=rf,
        )
        best_strat_name = algo_bundle["best_strategy"]
        best_strat = algo_bundle["results"][best_strat_name]
        wf = walk_forward_validation(
            eval_prices[t],
            vol_series.reindex(eval_prices.index) if vol_series is not None else None,
            mode="long_only",
            periods_per_year=periods_per_year,
            rf=rf,
        )
        if wf.get("status") == "ok":
            oos_sharpe = float(wf["oos_sharpe"])
            oos_excess = float(wf["oos_cum_return"] - wf["bh_cum_return"])
        else:
            oos_sharpe = float(best_strat.sharpe)
            oos_excess = float(best_strat.cum_return - algo_bundle["results"]["Buy & Hold (Benchmark)"].cum_return)

        latest_comb_sig = float(algo_bundle["positions"]["Combined Strategy"].iloc[-1])
        s_oos_sh = _piecewise_score(oos_sharpe, [-0.5, 0.0, 0.5, 1.0, 1.6], [15.0, 38.0, 58.0, 78.0, 94.0])
        s_oos_ex = _piecewise_score(oos_excess, [-30.0, -5.0, 5.0, 25.0, 60.0], [22.0, 42.0, 58.0, 76.0, 92.0])
        s_wr = _piecewise_score(best_strat.trade_win_rate, [25.0, 45.0, 55.0, 68.0, 85.0], [20.0, 45.0, 60.0, 78.0, 92.0])
        s_sig = 75.0 if latest_comb_sig > 0 else 40.0
        p_algo = 0.40 * s_oos_sh + 0.25 * s_oos_ex + 0.20 * s_wr + 0.15 * s_sig

        # Pillar 5: Econometric & Regime Health (0-100)
        markov = markov_regime_analysis(eval_returns[t], periods_per_year=periods_per_year)
        if markov.get("status") == "ok":
            cur_reg = markov["current_regime"]
            reg_score = 80.0 if "Low-Vol" in cur_reg else (58.0 if "Normal" in cur_reg else 28.0)
        else:
            cur_reg = "Unavailable"
            reg_score = 50.0

        ardl_verdict = "Not run"
        ardl_score = 55.0
        if not eval_bench.empty and len(eval_prices[t]) >= 45:
            b_prices_aligned = (1.0 + eval_bench).cumprod()
            log_y = np.log(eval_prices[t].reindex(b_prices_aligned.index).dropna())
            log_x = pd.DataFrame({"Benchmark": np.log(b_prices_aligned.reindex(log_y.index).dropna())})
            ardl_res = fit_ardl_uecm(log_y, log_x, maxlag=3, maxorder=2)
            if ardl_res.get("status") == "ok":
                ardl_verdict = ardl_res["bounds_verdict"]
                ect_val = ardl_res["ect"]
                ect_p = ardl_res["ect_pvalue"]
                if -1.0 < ect_val < 0.0 and ect_p < 0.05:
                    ardl_score = 78.0 if "Cointegrated" in ardl_verdict else 66.0
                elif ect_val < 0.0:
                    ardl_score = 55.0
                else:
                    ardl_score = 38.0

        fevd_own = own_fevd_share.get(t, 60.0)
        s_fevd = _piecewise_score(fevd_own, [20.0, 45.0, 65.0, 85.0], [35.0, 52.0, 70.0, 86.0])
        p_econ = 0.45 * reg_score + 0.35 * ardl_score + 0.20 * s_fevd

        pillars = {
            "risk_adjusted": round(p_risk_adj, 2),
            "portfolio_div": round(p_portfolio, 2),
            "downside_garch": round(p_downside, 2),
            "algo_walkforward": round(p_algo, 2),
            "econometric_regime": round(p_econ, 2),
        }

        raw_signals = {
            "pillars": pillars,
            "weights_by_appetite": {
                k: float(weights_by_appetite[k].get(t, 0.0)) for k in ("Conservative", "Moderate", "Aggressive")
            },
        }

        # Evaluate primary chosen appetite
        primary_eval = _evaluate_single_appetite(
            t, raw_signals, risk_appetite, horizon_years, investment_amount, custom_weights=custom_pillar_weights
        )

        # Evaluate sensitivity across all 3 risk appetites
        sens_rows = []
        for app in ("Conservative", "Moderate", "Aggressive"):
            ev = _evaluate_single_appetite(t, raw_signals, app, horizon_years, investment_amount, custom_weights=None)
            sens_rows.append({
                "Risk Appetite": app,
                "Overall Score": round(ev["overall_score"], 1),
                "Risk Score": round(ev["risk_score"], 1),
                "Suggested Weight (%)": round(ev["suggested_weight_pct"], 1),
                "Allocation Amount": round(ev["suggested_amount"], 0),
                "Model Status": ev["classification"],
            })
        sens_df = pd.DataFrame(sens_rows)

        # Return Potential & Portfolio Suitability labels
        if ann_ret >= bench_ann_ret + 3.0 and sharpe >= 0.8:
            ret_pot = "Strong Historical Outperformer"
        elif ann_ret >= rf * 100.0:
            ret_pot = "Moderate Positive Compounding"
        else:
            ret_pot = "Subdued / Lagging Benchmark"

        if opt_w >= 0.20 and avg_corr < 0.65:
            port_suit = "Core Diversifier"
        elif opt_w >= 0.10:
            port_suit = "Satellite Holding"
        elif avg_corr >= 0.75:
            port_suit = "Redundant / High Sector Overlap"
        else:
            port_suit = "Minor Tactical Weight"

        # Horizon suitability
        if horizon_years == 5:
            if abs(mdd) < 35.0 and sharpe >= 0.6:
                horiz_suit = "Well-Suited for 5Y Compounding"
            else:
                horiz_suit = "Volatile for 5Y Core Holding"
        else:
            if p_algo >= 60.0 and "Stress" not in cur_reg:
                horiz_suit = "Favourable 1Y Tactical Profile"
            else:
                horiz_suit = "Cautious 1Y Tactical Outlook"

        # 1. What models found
        findings = [
            f"Portfolio & Return: {ann_ret:.2f}% ann. return vs {bench_ann_ret:.2f}% benchmark, Sharpe {sharpe:.2f}, Sortino {sortino:.2f}, optimal {risk_appetite} weight {opt_w * 100:.1f}%.",
            f"Downside risk: {ann_vol:.2f}% annualised volatility, {mdd:.2f}% maximum drawdown and {cvar95:.2f}% historical 95% CVaR. GARCH is not included in the base score.",
            f"Algorithmic & Walk-Forward: Best in-sample strategy '{best_strat_name}' (Sharpe {best_strat.sharpe:.2f}, trade win rate {best_strat.trade_win_rate:.1f}%); Walk-Forward OOS Sharpe {oos_sharpe:.2f}; current combined signal {'LONG' if latest_comb_sig > 0 else 'FLAT'}.",
            f"Econometrics & Markov Regime: Current Markov regime '{cur_reg}', ARDL equilibrium test '{ardl_verdict}', VAR own-shock FEVD share {fevd_own:.1f}%, avg pairwise correlation {avg_corr:.2f}.",
        ]

        # 2. Influencing metrics (sorted by weighted contribution vs neutral 50)
        sorted_pillars = sorted(
            PILLAR_LABELS.keys(),
            key=lambda k: (pillars[k] - 50.0) * primary_eval["weights"][k],
            reverse=True,
        )
        influencers = [
            f"{PILLAR_LABELS[k]}: {pillars[k]:.1f}/100 (weight {primary_eval['weights'][k]*100:.0f}%, adds {primary_eval['pillar_contribs'][k]:.1f} pts)"
            for k in sorted_pillars
        ]

        # 3. Why scored
        score_expl = (
            f"Composite score {primary_eval['overall_score']:.1f}/100 is the weighted sum across all five analytical pillars under "
            f"{risk_appetite} weights (Risk-Adjusted {primary_eval['weights']['risk_adjusted']*100:.0f}%, "
            f"Portfolio {primary_eval['weights']['portfolio_div']*100:.0f}%, "
            f"Downside Risk {primary_eval['weights']['downside_garch']*100:.0f}%, "
            f"Algo Walk-Forward {primary_eval['weights']['algo_walkforward']*100:.0f}%, "
            f"Econometric/Regime {primary_eval['weights']['econometric_regime']*100:.0f}%). "
            f"Risk score {primary_eval['risk_score']:.1f}/100 equals 100 minus the downside-risk safety score ({pillars['downside_garch']:.1f})."
        )

        # 4. Invalidation risks
        risks: list[str] = []
        if abs(mdd) >= 30.0:
            risks.append(f"Deep historical drawdown ({mdd:.1f}%): severe tail stress can recur during banking liquidity squeezes.")
        if avg_corr >= 0.65:
            risks.append(f"High sector correlation ({avg_corr:.2f}): limits intra-portfolio diversification during systemic sell-offs.")
        if wf.get("status") == "ok" and wf["sharpe_decay"] > 0.35:
            risks.append(f"Walk-forward Sharpe decay ({wf['sharpe_decay']:.2f}): in-sample technical alpha degraded out-of-sample.")
        if "Stress" in cur_reg:
            risks.append("Asset is currently in the Markov High-Vol Stress regime.")
        if not risks:
            risks.append("Regime shift, macro rate shock, or breakdown in historical return/volatility relationships could invalidate historical edge.")

        decisions.append(
            StockDecision(
                ticker=t,
                company_name=cname,
                overall_score=round(primary_eval["overall_score"], 1),
                risk_score=round(primary_eval["risk_score"], 1),
                return_potential=ret_pot,
                portfolio_suitability=port_suit,
                suggested_weight_pct=round(primary_eval["suggested_weight_pct"], 1),
                suggested_amount=round(primary_eval["suggested_amount"], 2),
                horizon_suitability=horiz_suit,
                classification=primary_eval["classification"],
                disagreement_flag=primary_eval["disagreement"],
                disagreement_summary=primary_eval["disagreement_summary"],
                pillar_scores=pillars,
                pillar_contributions={k: round(v, 2) for k, v in primary_eval["pillar_contribs"].items()},
                key_metrics={
                    "Ann Return (%)": round(ann_ret, 2),
                    "Ann Vol (%)": round(ann_vol, 2),
                    "Sharpe": round(sharpe, 2),
                    "Max DD (%)": round(mdd, 2),
                    "OOS Sharpe": round(oos_sharpe, 2),
                    "Best Strategy": best_strat_name,
                    "Regime": cur_reg,
                },
                what_models_found=findings,
                influencing_metrics=influencers,
                score_explanation=score_expl,
                invalidation_risks=risks,
                appetite_sensitivity=sens_df,
            )
        )

    # Sort purely by computed model overall_score descending
    decisions.sort(key=lambda d: d.overall_score if d.overall_score is not None else -1.0, reverse=True)

    summary_rows = []
    for d in decisions:
        summary_rows.append({
            "Ticker": d.ticker,
            "Company": d.company_name,
            "Overall Score": d.overall_score,
            "Risk Score": d.risk_score,
            "Model Status": d.classification,
            "Suggested Weight (%)": d.suggested_weight_pct,
            "Suggested Amount": round(d.suggested_amount, 0),
            "Return Potential": d.return_potential,
            "Portfolio Role": d.portfolio_suitability,
            "Horizon Fit": d.horizon_suitability,
            "Models Disagree": "Yes" if d.disagreement_flag else "No",
        })

    return {
        "status": "ok",
        "decisions": decisions,
        "summary_table": pd.DataFrame(summary_rows),
        "weights_used": normalize_weights(custom_pillar_weights or DEFAULT_PILLAR_WEIGHTS[risk_appetite]),
    }
