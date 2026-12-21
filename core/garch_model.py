"""GARCH(1,1) conditional volatility estimation and multi-step forecasting."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from statsmodels.stats.diagnostic import acorr_ljungbox


def fit_garch11(
    returns: pd.Series,
    periods_per_year: int = 252,
    dist: str = "normal",
    forecast_horizon: int = 10,
) -> dict[str, Any]:
    """
    Fit a GARCH(1,1) model on percentage returns and annualise conditional volatility.
    Returns structured diagnostics and handles short series gracefully.
    """
    r = returns.dropna().astype(float)
    if len(r) < 50:
        return {
            "status": "insufficient_data",
            "reason": f"GARCH(1,1) requires at least 50 return observations (got {len(r)}).",
        }

    r_pct = r * 100.0
    try:
        try:
            from arch import arch_model
        except ImportError as exc:
            return {"status": "unavailable", "reason": "Optional GARCH extension requires the 'arch' package. Install it with `pip install arch`."}
        # Rescaling improves numerical stability for return series with small variance.
        model = arch_model(r_pct, mean="Constant", vol="GARCH", p=1, q=1, dist=dist, rescale=True)
        res = model.fit(disp="off", show_warning=False)

        # A boundary estimate (alpha + beta ~= 1) is effectively an IGARCH fit,
        # not a finite-variance stationary GARCH(1,1). Retry without a mean term,
        # which can be weakly identified for daily equity returns.
        params = res.params
        alpha1 = float(params.get("alpha[1]", 0.0))
        beta1 = float(params.get("beta[1]", 0.0))
        if (alpha1 + beta1) >= 0.999 or getattr(res, "convergence_flag", 0) != 0:
            retry_model = arch_model(r_pct, mean="Zero", vol="GARCH", p=1, q=1, dist=dist, rescale=True)
            retry_res = retry_model.fit(disp="off", show_warning=False)
            retry_params = retry_res.params
            retry_persistence = float(retry_params.get("alpha[1]", 0.0)) + float(retry_params.get("beta[1]", 0.0))
            if getattr(retry_res, "convergence_flag", 0) == 0 and retry_persistence < 0.999:
                res = retry_res
    except Exception as exc:
        return {"status": "error", "reason": f"GARCH(1,1) estimation failed: {exc}"}

    params = res.params
    pvals = res.pvalues
    omega = float(params.get("omega", np.nan))
    alpha1 = float(params.get("alpha[1]", 0.0))
    beta1 = float(params.get("beta[1]", 0.0))
    persistence = alpha1 + beta1
    if not np.isfinite(persistence) or persistence >= 0.999 or omega <= 0 or getattr(res, "convergence_flag", 0) != 0:
        return {
            "status": "unstable_fit",
            "reason": (
                "The GARCH optimizer returned a non-stationary or non-converged estimate "
                f"(alpha + beta = {persistence:.4f}). A reliable finite-variance forecast is unavailable. "
                "Try another error distribution or a longer return history."
            ),
        }

    # Conditional volatility in decimal return units -> annualised (%)
    cond_vol_periodic = res.conditional_volatility / 100.0
    cond_vol_ann = cond_vol_periodic * np.sqrt(periods_per_year) * 100.0
    latest_vol_ann = float(cond_vol_ann.iloc[-1])
    mean_vol_ann = float(cond_vol_ann.mean())

    if persistence < 0.999 and omega > 0:
        uncond_var_pct = omega / max(1.0 - persistence, 1e-6)
        uncond_vol_ann = float((np.sqrt(uncond_var_pct) / 100.0) * np.sqrt(periods_per_year) * 100.0)
    else:
        uncond_vol_ann = mean_vol_ann

    vol_pct_rank = float((cond_vol_ann <= latest_vol_ann).mean() * 100.0)
    if vol_pct_rank >= 80.0:
        regime = "Stress (Top Quintile)"
    elif vol_pct_rank >= 60.0:
        regime = "Elevated"
    elif vol_pct_rank >= 25.0:
        regime = "Normal"
    else:
        regime = "Low Volatility"

    # Multi-step analytic forecast
    try:
        fcast = res.forecast(horizon=forecast_horizon, reindex=False)
        fcast_var_pct = fcast.variance.iloc[-1].values
        fcast_vol_ann = (np.sqrt(np.maximum(fcast_var_pct, 0.0)) / 100.0) * np.sqrt(periods_per_year) * 100.0
    except Exception:
        fcast_vol_ann = np.full(forecast_horizon, latest_vol_ann)

    # Standardized residual diagnostics (ARCH remaining / autocorrelation)
    std_resid = res.std_resid.dropna()
    try:
        lb_sq = acorr_ljungbox(std_resid ** 2, lags=[min(10, max(2, len(std_resid) // 5))], return_df=True)
        lb_sq_p = float(lb_sq["lb_pvalue"].iloc[-1])
    except Exception:
        lb_sq_p = np.nan

    param_df = pd.DataFrame({
        "Parameter": params.index,
        "Estimate": params.values,
        "Std Error": res.std_err.values,
        "p-value": pvals.values,
    })

    return {
        "status": "ok",
        "converged": bool(getattr(res, "convergence_flag", 0) == 0),
        "convergence_flag": int(getattr(res, "convergence_flag", 0)),
        "dist": dist,
        "n_obs": int(len(r)),
        "omega": omega,
        "alpha1": alpha1,
        "beta1": beta1,
        "persistence": persistence,
        "latest_cond_vol_ann": latest_vol_ann,
        "mean_cond_vol_ann": mean_vol_ann,
        "unconditional_vol_ann": uncond_vol_ann,
        "vol_percentile": vol_pct_rank,
        "regime": regime,
        "aic": float(res.aic),
        "bic": float(res.bic),
        "loglikelihood": float(res.loglikelihood),
        "lb_sq_pvalue": lb_sq_p,
        "cond_vol_series": cond_vol_ann,
        "std_resid": std_resid,
        "forecast_vol_ann": pd.Series(
            fcast_vol_ann,
            index=[f"t+{i}" for i in range(1, len(fcast_vol_ann) + 1)],
            name="Forecast Ann. Vol (%)",
        ),
        "params_table": param_df,
        "summary_text": str(res.summary()),
    }
