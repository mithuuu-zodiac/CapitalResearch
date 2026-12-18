"""Portfolio analytics, optimisation, risk decomposition, goal programming, and Markov regime analysis."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import kurtosis, skew

from config.settings import APPETITE_PROFILE, RiskAppetiteType
from core.feature_engineering import compute_drawdowns


@dataclass
class PortfolioAllocation:
    name: str
    weights: pd.Series
    ann_return: float
    ann_vol: float
    sharpe: float
    sortino: float
    max_drawdown: float
    var_95: float
    cvar_95: float
    note: str = ""


def _periodic_rf(rf: float, periods_per_year: int) -> float:
    return (1.0 + rf) ** (1.0 / periods_per_year) - 1.0


def exploratory_metrics(
    returns: pd.DataFrame,
    rf: float = 0.065,
    periods_per_year: int = 252,
    benchmark_returns: pd.Series | None = None,
) -> pd.DataFrame:
    """Compute exploratory return, risk, and benchmark-relative metrics for every asset."""
    p_rf = _periodic_rf(rf, periods_per_year)
    rows: dict[str, dict[str, float]] = {}

    for col in returns.columns:
        r = returns[col].dropna()
        n = len(r)
        if n < 2:
            continue
        cum_ret = float((1.0 + r).prod() - 1.0)
        ann_ret = float((1.0 + r).prod() ** (periods_per_year / n) - 1.0)
        ann_vol = float(r.std(ddof=1) * np.sqrt(periods_per_year))
        excess = r - p_rf
        downside = np.minimum(0.0, r - p_rf)
        downside_dev = float(np.sqrt(np.mean(downside ** 2)) * np.sqrt(periods_per_year))

        sharpe = float((excess.mean() * periods_per_year) / ann_vol) if ann_vol > 1e-12 else np.nan
        sortino = float((excess.mean() * periods_per_year) / downside_dev) if downside_dev > 1e-12 else np.nan
        _, mdd = compute_drawdowns(r)
        calmar = float(ann_ret / abs(mdd)) if mdd < -1e-12 else np.nan
        var95 = float(r.quantile(0.05))
        cvar95 = float(r[r <= var95].mean()) if (r <= var95).any() else var95

        row: dict[str, float] = {
            "Cumulative Return (%)": cum_ret * 100.0,
            "Annualised Return (%)": ann_ret * 100.0,
            "Annualised Volatility (%)": ann_vol * 100.0,
            "Sharpe Ratio": sharpe,
            "Sortino Ratio": sortino,
            "Max Drawdown (%)": float(mdd) * 100.0,
            "Calmar Ratio": calmar,
            "Hist. VaR 95% (%)": var95 * 100.0,
            "Hist. CVaR 95% (%)": cvar95 * 100.0,
            "Skewness": float(skew(r)),
            "Excess Kurtosis": float(kurtosis(r)),
        }

        if benchmark_returns is not None and not benchmark_returns.empty:
            b = benchmark_returns.reindex(r.index).dropna()
            rr = r.reindex(b.index)
            if len(b) >= 5 and b.var(ddof=1) > 1e-14:
                beta = float(np.cov(rr, b, ddof=1)[0, 1] / b.var(ddof=1))
                b_ann_ret = float((1.0 + b).prod() ** (periods_per_year / len(b)) - 1.0)
                alpha = ann_ret - (rf + beta * (b_ann_ret - rf))
                treynor = (ann_ret - rf) / beta if abs(beta) > 1e-8 else np.nan
                row["Beta vs Benchmark"] = beta
                row["Jensen Alpha (%)"] = alpha * 100.0
                row["Treynor Ratio"] = treynor

        rows[str(col)] = row

    return pd.DataFrame(rows).T


def correlation_and_covariance(
    returns: pd.DataFrame,
    periods_per_year: int = 252,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return correlation matrix and annualised covariance matrix."""
    corr = returns.corr()
    cov_ann = returns.cov() * periods_per_year
    return corr, cov_ann


def _normalize_weights(w: np.ndarray, max_weight: float = 1.0) -> np.ndarray:
    """Project weights onto the long-only capped simplex (sum=1, 0<=w_i<=cap)."""
    values = np.asarray(w, dtype=float)
    if values.ndim != 1 or len(values) == 0 or not np.isfinite(values).all():
        raise ValueError("Weights must be a non-empty finite one-dimensional array.")
    n = len(values)
    cap = float(max_weight)
    if cap < 1.0 / n - 1e-12 or cap > 1.0:
        raise ValueError(f"max_weight must be between {1.0/n:.6f} and 1.0 for {n} assets.")
    # Euclidean projection: w_i = clip(v_i - lambda, 0, cap), with sum(w)=1.
    lo = float(values.min() - cap)
    hi = float(values.max())
    for _ in range(100):
        mid = (lo + hi) / 2.0
        total = np.clip(values - mid, 0.0, cap).sum()
        if total > 1.0:
            lo = mid
        else:
            hi = mid
    projected = np.clip(values - (lo + hi) / 2.0, 0.0, cap)
    # Correct tiny floating point residual only within available capacity.
    residual = 1.0 - float(projected.sum())
    if abs(residual) > 1e-10:
        room = (cap - projected) if residual > 0 else projected
        available = float(room.sum())
        if available <= abs(residual):
            raise ValueError("Could not project weights onto the requested capped simplex.")
        projected += np.sign(residual) * abs(residual) * room / available
    return projected


def _solve_slsqp(
    objective,
    n: int,
    max_weight: float = 1.0,
    extra_cons: tuple[dict[str, Any], ...] = (),
    x0: np.ndarray | None = None,
) -> tuple[np.ndarray, bool]:
    """Solve a constrained long-only allocation and verify the returned candidate."""
    if n < 1:
        raise ValueError("At least one asset is required for optimisation.")
    cap = float(max_weight)
    if not (1.0 / n - 1e-12 <= cap <= 1.0):
        raise ValueError(f"max_weight must be in [{1.0/n:.6f}, 1.0].")
    bounds = [(0.0, cap)] * n
    cons = [{"type": "eq", "fun": lambda w: float(np.sum(w) - 1.0)}, *extra_cons]
    init = _normalize_weights(x0 if x0 is not None else np.full(n, 1.0/n), cap)

    def feasible(w: np.ndarray, tol: float = 1e-6) -> bool:
        if w.shape != (n,) or not np.isfinite(w).all():
            return False
        if abs(float(w.sum()) - 1.0) > tol or np.min(w) < -tol or np.max(w) > cap + tol:
            return False
        for con in extra_cons:
            value = float(con["fun"](w))
            if not np.isfinite(value) or value < -tol:
                return False
        return True

    try:
        init_ok = feasible(init)
        res = minimize(objective, init, method="SLSQP", bounds=bounds, constraints=cons,
                       options={"maxiter": 1000, "ftol": 1e-10, "disp": False})
        if res.success and res.x is not None:
            candidate = _normalize_weights(res.x, cap)
            if feasible(candidate) and np.isfinite(float(objective(candidate))):
                return candidate, True
        if init_ok and np.isfinite(float(objective(init))):
            return init, False
        raise RuntimeError(f"Portfolio optimisation failed or constraints are infeasible: {getattr(res, 'message', 'unknown solver error')}")
    except (FloatingPointError, ValueError) as exc:
        if feasible(init) and np.isfinite(float(objective(init))):
            return init, False
        raise RuntimeError(f"Portfolio optimisation could not find a feasible allocation: {exc}") from exc


def _moments(returns: pd.DataFrame, periods_per_year: int) -> tuple[np.ndarray, np.ndarray]:
    clean = returns.replace([np.inf, -np.inf], np.nan).dropna(how="any")
    if clean.empty or clean.shape[1] < 1:
        raise ValueError("Returns contain no complete finite observations.")
    returns = clean
    mu_ann = returns.mean().values * periods_per_year
    cov_ann = returns.cov().values * periods_per_year
    # Small ridge for numerical stability on singular covariance matrices
    cov_ann = cov_ann + np.eye(len(mu_ann)) * 1e-8
    return mu_ann, cov_ann


def _build_allocation(
    name: str,
    weights: np.ndarray,
    returns: pd.DataFrame,
    rf: float,
    periods_per_year: int,
    note: str = "",
) -> PortfolioAllocation:
    w_series = pd.Series(weights, index=returns.columns, name=name)
    port_r = returns.values @ weights
    port_s = pd.Series(port_r, index=returns.index)
    n = len(port_s)
    p_rf = _periodic_rf(rf, periods_per_year)

    ann_ret = float((1.0 + port_s).prod() ** (periods_per_year / max(n, 1)) - 1.0)
    ann_vol = float(port_s.std(ddof=1) * np.sqrt(periods_per_year))
    excess = port_s - p_rf
    downside = np.minimum(0.0, excess)
    down_dev = float(np.sqrt(np.mean(downside ** 2)) * np.sqrt(periods_per_year))
    sharpe = float((excess.mean() * periods_per_year) / ann_vol) if ann_vol > 1e-12 else 0.0
    sortino = float((excess.mean() * periods_per_year) / down_dev) if down_dev > 1e-12 else 0.0
    _, mdd = compute_drawdowns(port_s)
    var95 = float(port_s.quantile(0.05))
    cvar95 = float(port_s[port_s <= var95].mean()) if (port_s <= var95).any() else var95

    return PortfolioAllocation(
        name=name,
        weights=w_series,
        ann_return=ann_ret,
        ann_vol=ann_vol,
        sharpe=sharpe,
        sortino=sortino,
        max_drawdown=float(mdd),
        var_95=var95,
        cvar_95=cvar95,
        note=note,
    )


def equal_weight_portfolio(returns: pd.DataFrame, rf: float = 0.065, periods_per_year: int = 252) -> PortfolioAllocation:
    n = returns.shape[1]
    w = np.full(n, 1.0 / n)
    return _build_allocation("Equal Weight", w, returns, rf, periods_per_year, "1/N naive diversification benchmark")


def min_variance_portfolio(
    returns: pd.DataFrame,
    rf: float = 0.065,
    periods_per_year: int = 252,
    max_weight: float = 1.0,
) -> PortfolioAllocation:
    _, cov_ann = _moments(returns, periods_per_year)
    n = returns.shape[1]
    w, converged = _solve_slsqp(lambda w: float(w @ cov_ann @ w), n, max_weight=max_weight)
    note = ("Minimises variance using the sample covariance. Displayed annualised return is realised geometric; frontier/optimiser expected return uses arithmetic annualisation." if converged else "Solver did not converge; feasible equal-weight fallback returned.")
    return _build_allocation("Minimum Variance", w, returns, rf, periods_per_year, note)


def max_sharpe_portfolio(
    returns: pd.DataFrame,
    rf: float = 0.065,
    periods_per_year: int = 252,
    max_weight: float = 1.0,
) -> PortfolioAllocation:
    mu_ann, cov_ann = _moments(returns, periods_per_year)
    n = returns.shape[1]

    def neg_sharpe(w: np.ndarray) -> float:
        ret = float(w @ mu_ann)
        vol = float(np.sqrt(max(w @ cov_ann @ w, 1e-12)))
        return -(ret - rf) / vol

    best_w = np.full(n, 1.0 / n)
    any_ok = False
    best_val = neg_sharpe(best_w)
    # Multi-start from equal weight and highest-Sharpe single asset
    starts = [np.full(n, 1.0 / n)]
    ind_sharpe = (mu_ann - rf) / np.sqrt(np.diag(cov_ann))
    top_idx = int(np.argmax(ind_sharpe))
    s_top = np.full(n, 0.02 / max(n - 1, 1))
    s_top[top_idx] = 1.0 - 0.02
    starts.append(_normalize_weights(s_top, max_weight))

    for x0 in starts:
        w, ok = _solve_slsqp(neg_sharpe, n, max_weight=max_weight, x0=x0)
        val = neg_sharpe(w)
        any_ok = any_ok or ok
        if ok and val < best_val:
            best_val = val
            best_w = w
    note = ("Maximises arithmetic expected excess return per unit of covariance risk. Displayed annualised return is realised geometric." if any_ok else "No optimiser start converged; feasible equal-weight fallback returned.")
    return _build_allocation("Maximum Sharpe Ratio", best_w, returns, rf, periods_per_year, note)


def max_return_constrained_portfolio(
    returns: pd.DataFrame,
    target_ann_vol: float = 0.24,
    rf: float = 0.065,
    periods_per_year: int = 252,
    max_weight: float = 1.0,
) -> PortfolioAllocation:
    """Maximise expected annual return subject to annualised volatility <= target_ann_vol."""
    mu_ann, cov_ann = _moments(returns, periods_per_year)
    n = returns.shape[1]

    min_var = min_variance_portfolio(returns, rf, periods_per_year, max_weight=max_weight)
    min_var_vol = float(np.sqrt(min_var.weights.values @ cov_ann @ min_var.weights.values))

    if target_ann_vol <= min_var_vol:
        return PortfolioAllocation(
            name="Max Return (Vol-Constrained)",
            weights=min_var.weights,
            ann_return=min_var.ann_return,
            ann_vol=min_var.ann_vol,
            sharpe=min_var.sharpe,
            sortino=min_var.sortino,
            max_drawdown=min_var.max_drawdown,
            var_95=min_var.var_95,
            cvar_95=min_var.cvar_95,
            note=f"Target vol ({target_ann_vol:.1%}) is below Min-Var floor ({min_var_vol:.1%}); defaulted to Min-Var.",
        )

    cons = ({"type": "ineq", "fun": lambda w: (target_ann_vol ** 2) - float(w @ cov_ann @ w)},)
    w, converged = _solve_slsqp(lambda w: -float(w @ mu_ann), n, max_weight=max_weight, extra_cons=cons, x0=min_var.weights.values)
    return _build_allocation(
        "Max Return (Vol-Constrained)",
        w,
        returns,
        rf,
        periods_per_year,
        f"Maximises arithmetic expected return within {target_ann_vol:.1%} volatility ceiling; displayed annualised return is realised geometric." if converged else "Solver did not converge; feasible minimum-variance fallback returned.",
    )


def mean_reversion_portfolio(
    prices: pd.DataFrame,
    returns: pd.DataFrame,
    rf: float = 0.065,
    periods_per_year: int = 252,
    lookback: int = 60,
    max_weight: float = 1.0,
) -> PortfolioAllocation:
    """
    Construct a long-only Mean Reversion Portfolio combining:
    1) Negative rolling z-score deviation (oversold relative to trailing equilibrium)
    2) Ornstein-Uhlenbeck / AR(1) mean-reversion speed on detrended log prices.
    """
    n = returns.shape[1]
    lb = min(lookback, max(len(prices) - 2, 10))
    log_p = np.log(prices)
    roll_mean = log_p.rolling(lb).mean()
    roll_std = log_p.rolling(lb).std().replace(0.0, np.nan)
    latest_z = ((log_p - roll_mean) / roll_std).iloc[-1].fillna(0.0)

    # Estimate AR(1) reversion speed theta = -ln(phi) on demeaned trailing log prices
    speeds = {}
    for col in log_p.columns:
        s = (log_p[col] - roll_mean[col]).dropna()
        if len(s) >= 20:
            x = s.iloc[:-1].values
            y = s.iloc[1:].values
            denom = float(np.dot(x, x))
            phi = float(np.dot(x, y) / denom) if denom > 1e-12 else 0.99
            phi = float(np.clip(phi, 0.05, 0.999))
            speeds[col] = -np.log(phi)
        else:
            speeds[col] = 0.05
    speed_s = pd.Series(speeds)

    # Oversold assets (-z > 0) with faster reversion speed get higher signal
    raw_score = np.maximum(0.0, -latest_z) * (0.5 + speed_s)
    if raw_score.sum() <= 1e-8:
        # Fallback: softmax over negative z-scores so all weights remain valid
        shifted = -latest_z - (-latest_z).max()
        raw_score = np.exp(shifted) * (0.5 + speed_s)

    w = _normalize_weights(raw_score.values, max_weight=max_weight)
    return _build_allocation(
        "Mean Reversion",
        w,
        returns,
        rf,
        periods_per_year,
        f"Weights oversold assets via {lb}-bar z-score & AR(1) reversion speed",
    )


def compute_efficient_frontier(
    returns: pd.DataFrame,
    rf: float = 0.065,
    periods_per_year: int = 252,
    n_points: int = 35,
    max_weight: float = 1.0,
) -> pd.DataFrame:
    """Compute long-only Markowitz efficient frontier."""
    mu_ann, cov_ann = _moments(returns, periods_per_year)
    n = returns.shape[1]
    w_min = min_variance_portfolio(returns, rf, periods_per_year, max_weight=max_weight).weights.values
    r_min = float(w_min @ mu_ann)

    # Max feasible return respecting max_weight
    w_max_ret, _ = _solve_slsqp(lambda w: -float(w @ mu_ann), n, max_weight=max_weight)
    r_max = float(w_max_ret @ mu_ann)

    if r_max <= r_min + 1e-6:
        r_max = r_min + 1e-4

    targets = np.linspace(r_min, r_max, n_points)
    rows: list[dict[str, float]] = []

    for tgt in targets:
        cons = ({"type": "eq", "fun": lambda w, t=tgt: float(w @ mu_ann) - t},)
        w, ok = _solve_slsqp(lambda w: float(w @ cov_ann @ w), n, max_weight=max_weight, extra_cons=cons, x0=w_min)
        if ok:
            ret = float(w @ mu_ann)
            vol = float(np.sqrt(max(w @ cov_ann @ w, 1e-12)))
            sharpe = (ret - rf) / vol if vol > 1e-12 else 0.0
            entry = {
                "Return (%)": ret * 100.0,
                "Volatility (%)": vol * 100.0,
                "Sharpe": sharpe,
            }
            for col, wt in zip(returns.columns, w):
                entry[str(col)] = float(wt)
            rows.append(entry)

    return pd.DataFrame(rows)


def simulate_random_portfolios(
    returns: pd.DataFrame,
    rf: float = 0.065,
    periods_per_year: int = 252,
    n_portfolios: int = 1500,
    seed: int = 42,
) -> pd.DataFrame:
    """Monte Carlo random long-only portfolios for frontier visualization."""
    rng = np.random.default_rng(seed)
    mu_ann, cov_ann = _moments(returns, periods_per_year)
    n = returns.shape[1]
    weights = rng.dirichlet(np.ones(n), size=n_portfolios)
    rets = weights @ mu_ann
    vols = np.sqrt(np.einsum("ij,jk,ik->i", weights, cov_ann, weights))
    sharpes = (rets - rf) / np.where(vols > 1e-12, vols, np.nan)
    hhi = np.sum(weights ** 2, axis=1)
    return pd.DataFrame({
        "Return (%)": rets * 100.0,
        "Volatility (%)": vols * 100.0,
        "Sharpe": sharpes,
        "HHI": hhi,
    })


def portfolio_risk_report(
    returns: pd.DataFrame,
    weights: pd.Series,
    rf: float = 0.065,
    periods_per_year: int = 252,
) -> dict[str, Any]:
    """
    Compute VaR, CVaR, Concentration, Euler Marginal/Component Risk Contributions,
    and Diversification Benefits for a given weight vector.
    """
    w = weights.reindex(returns.columns).fillna(0.0).values
    w = w / w.sum() if w.sum() > 0 else np.full(len(w), 1.0 / len(w))

    port_r = pd.Series(returns.values @ w, index=returns.index)
    mu_p = float(port_r.mean())
    sd_p = float(port_r.std(ddof=1))

    # Historical VaR & CVaR
    h_var95 = float(port_r.quantile(0.05))
    h_var99 = float(port_r.quantile(0.01))
    h_cvar95 = float(port_r[port_r <= h_var95].mean()) if (port_r <= h_var95).any() else h_var95
    h_cvar99 = float(port_r[port_r <= h_var99].mean()) if (port_r <= h_var99).any() else h_var99

    # Parametric Normal & Cornish-Fisher 95% VaR
    z95 = -1.6448536
    z99 = -2.3263479
    p_var95 = mu_p + z95 * sd_p
    p_var99 = mu_p + z99 * sd_p
    s = float(skew(port_r)) if len(port_r) > 5 else 0.0
    k = float(kurtosis(port_r)) if len(port_r) > 5 else 0.0
    z_cf = z95 + (z95 ** 2 - 1) * s / 6.0 + (z95 ** 3 - 3 * z95) * k / 24.0 - (2 * z95 ** 3 - 5 * z95) * (s ** 2) / 36.0
    cf_var95 = mu_p + z_cf * sd_p

    # Concentration
    hhi = float(np.sum(w ** 2))
    eff_n = 1.0 / hhi if hhi > 1e-12 else float(len(w))
    max_w = float(np.max(w))

    # Euler risk decomposition (annualised)
    cov_ann = returns.cov().values * periods_per_year
    port_vol_ann = float(np.sqrt(max(w @ cov_ann @ w, 1e-14)))
    mrc = (cov_ann @ w) / port_vol_ann
    crc = w * mrc
    prc = (crc / port_vol_ann) * 100.0

    standalone_vols = np.sqrt(np.diag(cov_ann))
    weighted_avg_vol = float(np.dot(w, standalone_vols))
    div_ratio = weighted_avg_vol / port_vol_ann if port_vol_ann > 1e-12 else 1.0
    vol_reduction_pct = ((weighted_avg_vol - port_vol_ann) / weighted_avg_vol * 100.0) if weighted_avg_vol > 1e-12 else 0.0

    risk_contrib_df = pd.DataFrame({
        "Asset": list(returns.columns),
        "Weight (%)": w * 100.0,
        "Standalone Vol (%)": standalone_vols * 100.0,
        "Marginal Risk Contrib (%)": mrc * 100.0,
        "Component Risk Contrib (%)": crc * 100.0,
        "Risk Share (%)": prc,
    })

    summary = {
        "Hist VaR 95% (%)": h_var95 * 100.0,
        "Hist CVaR 95% (%)": h_cvar95 * 100.0,
        "Hist VaR 99% (%)": h_var99 * 100.0,
        "Hist CVaR 99% (%)": h_cvar99 * 100.0,
        "Parametric VaR 95% (%)": p_var95 * 100.0,
        "Cornish-Fisher VaR 95% (%)": cf_var95 * 100.0,
        "HHI Concentration": hhi,
        "Effective N Assets": eff_n,
        "Max Single Weight (%)": max_w * 100.0,
        "Weighted Avg Asset Vol (%)": weighted_avg_vol * 100.0,
        "Portfolio Vol (%)": port_vol_ann * 100.0,
        "Diversification Vol Reduction (%)": vol_reduction_pct,
        "Diversification Ratio": div_ratio,
    }

    return {"summary": summary, "contributions": risk_contrib_df}


def goal_programming_allocation(
    returns: pd.DataFrame,
    rf: float = 0.065,
    periods_per_year: int = 252,
    target_ann_return: float = 0.16,
    max_ann_vol: float = 0.22,
    max_single_weight: float = 0.40,
    max_period_cvar95: float = 0.035,
    risk_appetite: RiskAppetiteType = "Moderate",
) -> dict[str, Any]:
    """
    Prescriptive Weighted Goal Programming for asset allocation.
    Minimises normalised deviations from Return, Volatility, Concentration, and Tail-Risk goals.
    """
    mu_ann, cov_ann = _moments(returns, periods_per_year)
    n = returns.shape[1]
    R = returns.values

    penalty_map = {
        "Conservative": {"ret": 1.0, "vol": 4.0, "conc": 2.5, "cvar": 3.5},
        "Moderate": {"ret": 2.5, "vol": 2.5, "conc": 2.0, "cvar": 2.0},
        "Aggressive": {"ret": 4.0, "vol": 1.2, "conc": 1.0, "cvar": 1.0},
    }
    pen = penalty_map[risk_appetite]

    def objective(w: np.ndarray) -> float:
        ret = float(w @ mu_ann)
        vol = float(np.sqrt(max(w @ cov_ann @ w, 1e-12)))
        hhi = float(np.sum(w ** 2))
        pr = R @ w
        q05 = np.quantile(pr, 0.05)
        tail = pr[pr <= q05]
        cvar_loss = float(-tail.mean()) if len(tail) > 0 else float(-q05)

        d_ret_shortfall = max(0.0, target_ann_return - ret) / max(abs(target_ann_return), 0.05)
        d_vol_excess = max(0.0, vol - max_ann_vol) / max(max_ann_vol, 0.05)
        d_conc_excess = max(0.0, float(np.max(w)) - max_single_weight) / max(max_single_weight, 0.1) + 0.5 * hhi
        d_cvar_excess = max(0.0, cvar_loss - max_period_cvar95) / max(max_period_cvar95, 0.01)

        return (
            pen["ret"] * d_ret_shortfall ** 2
            + pen["vol"] * d_vol_excess ** 2
            + pen["conc"] * d_conc_excess ** 2
            + pen["cvar"] * d_cvar_excess ** 2
        )

    w_opt, _ = _solve_slsqp(objective, n, max_weight=1.0)
    alloc = _build_allocation(
        "Goal Programming",
        w_opt,
        returns,
        rf,
        periods_per_year,
        f"Weighted goal deviations ({risk_appetite} priority profile)",
    )

    cvar_loss = abs(alloc.cvar_95)
    audit = pd.DataFrame([
        {
            "Goal": "Annualised Return",
            "Target": f">= {target_ann_return * 100:.2f}%",
            "Achieved": f"{alloc.ann_return * 100:.2f}%",
            "Deviation": f"{(alloc.ann_return - target_ann_return) * 100:+.2f}%",
            "Status": "Met" if alloc.ann_return >= target_ann_return - 1e-4 else "Shortfall",
        },
        {
            "Goal": "Annualised Volatility",
            "Target": f"<= {max_ann_vol * 100:.2f}%",
            "Achieved": f"{alloc.ann_vol * 100:.2f}%",
            "Deviation": f"{(alloc.ann_vol - max_ann_vol) * 100:+.2f}%",
            "Status": "Met" if alloc.ann_vol <= max_ann_vol + 1e-4 else "Exceeded",
        },
        {
            "Goal": "Max Single-Asset Weight",
            "Target": f"<= {max_single_weight * 100:.1f}%",
            "Achieved": f"{alloc.weights.max() * 100:.1f}%",
            "Deviation": f"{(alloc.weights.max() - max_single_weight) * 100:+.1f}%",
            "Status": "Met" if alloc.weights.max() <= max_single_weight + 1e-3 else "Exceeded",
        },
        {
            "Goal": "Periodic CVaR (95%) Loss",
            "Target": f"<= {max_period_cvar95 * 100:.2f}%",
            "Achieved": f"{cvar_loss * 100:.2f}%",
            "Deviation": f"{(cvar_loss - max_period_cvar95) * 100:+.2f}%",
            "Status": "Met" if cvar_loss <= max_period_cvar95 + 1e-4 else "Exceeded",
        },
    ])

    return {"allocation": alloc, "goal_audit": audit, "penalties": pen}


def markov_regime_analysis(
    returns: pd.Series,
    periods_per_year: int = 252,
    vol_window: int = 20,
) -> dict[str, Any]:
    """
    3-State Markov Chain market regime analysis:
      State 0: Low-Volatility Bull / Calm
      State 1: Normal / Transitional
      State 2: High-Volatility Stress
    Uses causal trailing volatility & return quantiles (no look-ahead) to label states,
    then estimates transition matrix P, stationary distribution, and expected regime durations.
    """
    r = returns.dropna()
    w = min(vol_window, max(len(r) // 6, 5))
    if len(r) < 30:
        return {"status": "insufficient_data", "reason": "Need at least 30 return observations for Markov regime estimation."}

    roll_vol = r.rolling(w, min_periods=w).std()
    # Use only information available before each observation to set its regime threshold.
    # A one-window warm-up is omitted rather than backfilled with future volatility.
    threshold_window = max(w * 5, 60)
    hist = roll_vol.shift(1)
    q33 = hist.rolling(threshold_window, min_periods=max(w, 20)).quantile(0.33)
    q67 = hist.rolling(threshold_window, min_periods=max(w, 20)).quantile(0.67)
    regime_frame = pd.concat([r.rename("return"), roll_vol.rename("vol"), q33.rename("q33"), q67.rename("q67")], axis=1).dropna()
    if len(regime_frame) < 30:
        return {"status": "insufficient_data", "reason": "Not enough observations after the causal volatility-threshold warm-up; use a longer history."}
    r = regime_frame["return"]
    roll_vol = regime_frame["vol"]
    q33 = regime_frame["q33"]
    q67 = regime_frame["q67"]

    labels = ["Low-Vol Calm", "Normal Regime", "High-Vol Stress"]
    states = np.where(roll_vol <= q33, 0, np.where(roll_vol <= q67, 1, 2))
    state_series = pd.Series(states, index=r.index, name="Regime")

    counts = np.zeros((3, 3), dtype=float)
    for s_prev, s_next in zip(states[:-1], states[1:]):
        counts[s_prev, s_next] += 1.0

    # Laplace small smoothing only if a row has zero transitions
    row_sums = counts.sum(axis=1, keepdims=True)
    for i in range(3):
        if row_sums[i, 0] == 0:
            counts[i, i] = 1.0
    trans_matrix = counts / counts.sum(axis=1, keepdims=True)

    # Stationary distribution pi such that pi @ P = pi
    eigvals, eigvecs = np.linalg.eig(trans_matrix.T)
    idx = int(np.argmin(np.abs(eigvals - 1.0)))
    pi = np.real(eigvecs[:, idx])
    if pi.sum() < 0:
        pi = -pi
    # Numerical eigenvectors can contain tiny negative components.
    pi = np.clip(pi, 0.0, None)
    pi = pi / pi.sum() if pi.sum() > 0 else np.full(3, 1.0 / 3.0)

    regime_stats = []
    for i, lbl in enumerate(labels):
        sub = r[state_series == i]
        p_stay = float(trans_matrix[i, i])
        exp_dur = (1.0 / (1.0 - p_stay)) if p_stay < 0.999 else float(len(r))
        ann_ret = float(((1.0 + sub).prod() ** (periods_per_year / max(len(sub), 1)) - 1.0) * 100.0) if len(sub) > 0 else 0.0
        ann_vol = float(sub.std(ddof=1) * np.sqrt(periods_per_year) * 100.0) if len(sub) > 1 else 0.0
        regime_stats.append({
            "Regime": lbl,
            "Frequency (%)": float((state_series == i).mean() * 100.0),
            "Stationary Prob (%)": float(pi[i] * 100.0),
            "Expected Duration (Bars)": round(exp_dur, 1),
            "Cond. Ann. Return (%)": round(ann_ret, 2),
            "Cond. Ann. Vol (%)": round(ann_vol, 2),
        })

    current_state_idx = int(states[-1])
    next_probs = pd.Series(trans_matrix[current_state_idx], index=labels, name="Next-Step Probability")

    return {
        "status": "ok",
        "labels": labels,
        "state_series": state_series,
        "transition_matrix": pd.DataFrame(trans_matrix, index=labels, columns=labels),
        "stationary_distribution": pd.Series(pi, index=labels),
        "regime_stats": pd.DataFrame(regime_stats),
        "current_regime": labels[current_state_idx],
        "current_regime_idx": current_state_idx,
        "next_step_probs": next_probs,
    }


def compare_portfolios(
    allocations: list[PortfolioAllocation],
    risk_appetite: RiskAppetiteType,
) -> tuple[pd.DataFrame, str, str]:
    """Compare portfolio allocations and explain which is preferable under selected risk appetite."""
    rows = []
    for a in allocations:
        rows.append({
            "Portfolio": a.name,
            "Ann. Return (%)": round(a.ann_return * 100.0, 2),
            "Ann. Volatility (%)": round(a.ann_vol * 100.0, 2),
            "Sharpe Ratio": round(a.sharpe, 3),
            "Sortino Ratio": round(a.sortino, 3),
            "Max Drawdown (%)": round(a.max_drawdown * 100.0, 2),
            "VaR 95% (%)": round(a.var_95 * 100.0, 2),
            "CVaR 95% (%)": round(a.cvar_95 * 100.0, 2),
            "Max Weight (%)": round(float(a.weights.max()) * 100.0, 1),
            "Rationale": a.note,
        })
    comp_df = pd.DataFrame(rows)

    preferred_name = str(APPETITE_PROFILE[risk_appetite]["preferred_portfolio"])
    by_name = {a.name: a for a in allocations}
    chosen = by_name.get(preferred_name, allocations[0])
    eq = by_name.get("Equal Weight")

    if eq is not None and chosen.name != eq.name:
        ret_diff = (chosen.ann_return - eq.ann_return) * 100.0
        vol_diff = (chosen.ann_vol - eq.ann_vol) * 100.0
        sharpe_diff = chosen.sharpe - eq.sharpe
        explanation = (
            f"Under a {risk_appetite} risk appetite, {chosen.name} is preferred because "
            f"it delivers {chosen.ann_return * 100:.2f}% annualised return at {chosen.ann_vol * 100:.2f}% volatility "
            f"(Sharpe {chosen.sharpe:.2f}, Max Drawdown {chosen.max_drawdown * 100:.2f}%). "
            f"Compared with the Equal Weight benchmark, it shifts annualised return by {ret_diff:+.2f} percentage points, "
            f"volatility by {vol_diff:+.2f} percentage points, and Sharpe Ratio by {sharpe_diff:+.2f}."
        )
    else:
        explanation = (
            f"Under a {risk_appetite} risk appetite, {chosen.name} achieves "
            f"{chosen.ann_return * 100:.2f}% annualised return at {chosen.ann_vol * 100:.2f}% volatility "
            f"(Sharpe {chosen.sharpe:.2f})."
        )

    return comp_df, chosen.name, explanation
