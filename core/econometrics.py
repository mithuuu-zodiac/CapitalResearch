"""Financial econometrics: ADF, DLM (Unrestricted, Almon Restricted, Koyck), ARDL/UECM, VAR, Johansen/VECM, and diagnostics."""
from __future__ import annotations

import warnings
from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import f as f_dist
from statsmodels.stats.diagnostic import acorr_ljungbox, het_breuschpagan
from statsmodels.stats.outliers_influence import variance_inflation_factor
from statsmodels.stats.stattools import durbin_watson, jarque_bera
from statsmodels.tsa.ardl import ARDL, UECM, ardl_select_order
from statsmodels.tsa.api import VAR
from statsmodels.tsa.stattools import adfuller, grangercausalitytests
from statsmodels.tsa.vector_ar.vecm import VECM, coint_johansen


def adf_stationarity_table(log_prices: pd.DataFrame) -> pd.DataFrame:
    """Run Augmented Dickey-Fuller tests on levels and first differences."""
    rows: list[dict[str, Any]] = []
    for col in log_prices.columns:
        s = log_prices[col].dropna()
        if len(s) < 20:
            rows.append({
                "Series": col,
                "ADF Stat (Level)": np.nan,
                "p-value (Level)": np.nan,
                "ADF Stat (1st Diff)": np.nan,
                "p-value (1st Diff)": np.nan,
                "Order": "Insufficient",
            })
            continue
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            lvl = adfuller(s, autolag="AIC")
            dif = adfuller(s.diff().dropna(), autolag="AIC")
        order = "I(0)" if lvl[1] < 0.05 else ("I(1)" if dif[1] < 0.05 else "I(2)+")
        rows.append({
            "Series": col,
            "ADF Stat (Level)": round(float(lvl[0]), 4),
            "p-value (Level)": round(float(lvl[1]), 4),
            "ADF Stat (1st Diff)": round(float(dif[0]), 4),
            "p-value (1st Diff)": round(float(dif[1]), 4),
            "Order": order,
        })
    return pd.DataFrame(rows)


def _lag_summary_metrics(betas: np.ndarray, lags: np.ndarray) -> dict[str, float]:
    """Compute short-run, long-run cumulative, mean lag, median lag, and weighted lag."""
    short_run = float(betas[0]) if len(betas) > 0 else np.nan
    long_run = float(np.sum(betas))
    abs_w = np.abs(betas)
    denom = float(abs_w.sum())

    if denom <= 1e-12:
        return {
            "short_run": short_run,
            "long_run": long_run,
            "mean_lag": np.nan,
            "median_lag": np.nan,
            "weighted_lag": np.nan,
        }

    norm_w = abs_w / denom
    mean_lag = float(np.sum(lags * norm_w))
    cum_w = np.cumsum(norm_w)
    med_idx = int(np.searchsorted(cum_w, 0.5))
    median_lag = float(lags[min(med_idx, len(lags) - 1)])

    signed_sum = float(np.sum(betas))
    weighted_lag = float(np.sum(lags * betas) / signed_sum) if abs(signed_sum) > 1e-12 else mean_lag
    return {
        "short_run": short_run,
        "long_run": long_run,
        "mean_lag": mean_lag,
        "median_lag": median_lag,
        "weighted_lag": weighted_lag,
    }


def _ols_diagnostics(res) -> dict[str, Any]:
    """Compute standard econometric residual and multicollinearity diagnostics for OLS."""
    resid = res.resid
    n = len(resid)
    max_lag = min(10, max(1, n // 5))
    try:
        lb = acorr_ljungbox(resid, lags=[max_lag], return_df=True)
        lb_p = float(lb["lb_pvalue"].iloc[-1])
    except Exception:
        lb_p = np.nan
    try:
        _, jb_p, _, _ = jarque_bera(resid)
        jb_p = float(jb_p)
    except Exception:
        jb_p = np.nan
    try:
        _, bp_p, _, _ = het_breuschpagan(resid, res.model.exog)
        bp_p = float(bp_p)
    except Exception:
        bp_p = np.nan

    exog = res.model.exog
    vif_vals = []
    if exog.shape[1] > 2:
        for i in range(1, exog.shape[1]):
            try:
                vif_vals.append(float(variance_inflation_factor(exog, i)))
            except Exception:
                pass
    max_vif = max(vif_vals) if vif_vals else 1.0

    return {
        "aic": float(res.aic),
        "bic": float(res.bic),
        "r2": float(res.rsquared),
        "adj_r2": float(res.rsquared_adj),
        "dw": float(durbin_watson(resid)),
        "lb_pvalue": lb_p,
        "jb_pvalue": jb_p,
        "bp_pvalue": bp_p,
        "max_vif": max_vif,
    }


def fit_unrestricted_dlm(
    y_ret: pd.Series,
    x_ret: pd.Series,
    max_lags: int = 4,
) -> dict[str, Any]:
    """
    Unrestricted Distributed Lag Model: Y_t = c + sum_{j=0..q} beta_j X_{t-j} + u_t.
    """
    cols = {f"Lag_{j}": x_ret.shift(j) for j in range(0, max_lags + 1)}
    df = pd.concat([y_ret.rename("Y"), pd.DataFrame(cols)], axis=1).dropna()
    if len(df) < max_lags + 15:
        return {"status": "insufficient_data", "reason": "Not enough observations for Unrestricted DLM."}

    X = sm.add_constant(df.drop(columns=["Y"]))
    res = sm.OLS(df["Y"], X).fit()
    lag_names = [f"Lag_{j}" for j in range(0, max_lags + 1)]
    betas = res.params[lag_names].values
    lags = np.arange(0, max_lags + 1, dtype=float)
    lag_stats = _lag_summary_metrics(betas, lags)

    ci = res.conf_int(alpha=0.05)
    coef_table = pd.DataFrame({
        "Term": res.params.index,
        "Coefficient": res.params.values,
        "Std Error": res.bse.values,
        "t-stat": res.tvalues.values,
        "p-value": res.pvalues.values,
        "CI Lower (95%)": ci.iloc[:, 0].values,
        "CI Upper (95%)": ci.iloc[:, 1].values,
    })

    return {
        "status": "ok",
        "model_obj": res,
        "n_obs": int(res.nobs),
        "max_lags": max_lags,
        "betas": pd.Series(betas, index=lag_names),
        "coef_table": coef_table,
        "actual_series": df["Y"],
        "fitted_series": res.fittedvalues,
        **lag_stats,
        "diagnostics": _ols_diagnostics(res),
    }


def fit_restricted_almon_dlm(
    y_ret: pd.Series,
    x_ret: pd.Series,
    max_lags: int = 4,
    poly_degree: int = 2,
) -> dict[str, Any]:
    """
    Restricted (Almon Polynomial) Distributed Lag Model:
    Restricts beta_j = sum_{m=0..d} gamma_m * j^m for j = 0..q,
    and performs the exact nested F-test against the Unrestricted DLM.
    """
    if max_lags <= poly_degree:
        poly_degree = max(1, max_lags - 1)

    unres = fit_unrestricted_dlm(y_ret, x_ret, max_lags=max_lags)
    if unres["status"] != "ok":
        return unres

    cols = {f"Lag_{j}": x_ret.shift(j) for j in range(0, max_lags + 1)}
    df = pd.concat([y_ret.rename("Y"), pd.DataFrame(cols)], axis=1).dropna()
    X_lags = df[[f"Lag_{j}" for j in range(0, max_lags + 1)]].values
    lags = np.arange(0, max_lags + 1, dtype=float)

    # Polynomial basis matrix W_{j,m} = j^m
    W = np.column_stack([lags ** m for m in range(0, poly_degree + 1)])
    Z = X_lags @ W
    Z_df = pd.DataFrame(Z, index=df.index, columns=[f"Almon_Z{m}" for m in range(0, poly_degree + 1)])
    res_r = sm.OLS(df["Y"], sm.add_constant(Z_df)).fit()

    gammas = res_r.params[[f"Almon_Z{m}" for m in range(0, poly_degree + 1)]].values
    betas_r = W @ gammas
    lag_stats = _lag_summary_metrics(betas_r, lags)

    # Exact nested F-test: H0 = polynomial restriction holds
    res_u = unres["model_obj"]
    ssr_r = float(res_r.ssr)
    ssr_u = float(res_u.ssr)
    q_restrictions = (max_lags + 1) - (poly_degree + 1)
    df_resid_u = int(res_u.df_resid)
    if q_restrictions > 0 and df_resid_u > 0 and ssr_u > 1e-16:
        f_stat = ((ssr_r - ssr_u) / q_restrictions) / (ssr_u / df_resid_u)
        f_pval = float(1.0 - f_dist.cdf(f_stat, q_restrictions, df_resid_u))
    else:
        f_stat, f_pval = np.nan, np.nan

    coef_table = pd.DataFrame({
        "Lag": [f"Lag_{j}" for j in range(0, max_lags + 1)],
        "Restricted Beta": betas_r,
        "Unrestricted Beta": unres["betas"].values,
    })

    return {
        "status": "ok",
        "poly_degree": poly_degree,
        "n_obs": int(res_r.nobs),
        "betas": pd.Series(betas_r, index=[f"Lag_{j}" for j in range(0, max_lags + 1)]),
        "coef_table": coef_table,
        "f_stat_vs_unrestricted": float(f_stat) if np.isfinite(f_stat) else np.nan,
        "f_pvalue": f_pval,
        "restriction_valid": bool(f_pval >= 0.05) if np.isfinite(f_pval) else True,
        **lag_stats,
        "diagnostics": _ols_diagnostics(res_r),
    }


def fit_koyck_dlm(y_ret: pd.Series, x_ret: pd.Series) -> dict[str, Any]:
    """
    Koyck Geometric Distributed Lag Model: Y_t = c + b0*X_t + lambda*Y_{t-1} + v_t.
    """
    df = pd.DataFrame({"Y": y_ret, "X": x_ret})
    df["Y_lag1"] = df["Y"].shift(1)
    df = df.dropna()
    if len(df) < 25:
        return {"status": "insufficient_data", "reason": "Not enough observations for Koyck model."}

    res = sm.OLS(df["Y"], sm.add_constant(df[["X", "Y_lag1"]])).fit()
    b0 = float(res.params["X"])
    lam = float(res.params["Y_lag1"])
    valid_decay = 0.0 < lam < 1.0

    mean_lag = float(lam / (1.0 - lam)) if valid_decay else np.nan
    median_lag = float(-np.log(2.0) / np.log(lam)) if valid_decay else np.nan
    long_run = float(b0 / (1.0 - lam)) if abs(1.0 - lam) > 1e-6 else np.nan

    lags = np.arange(0, 11)
    geom_weights = pd.Series([b0 * (lam ** k) for k in lags], index=[f"Lag_{k}" for k in lags], name="Geometric Weight")

    return {
        "status": "ok",
        "n_obs": int(res.nobs),
        "b0": b0,
        "b0_pvalue": float(res.pvalues["X"]),
        "lambda": lam,
        "lambda_pvalue": float(res.pvalues["Y_lag1"]),
        "valid_decay": valid_decay,
        "short_run": b0,
        "long_run": long_run,
        "mean_lag": mean_lag,
        "median_lag": median_lag,
        "weighted_lag": mean_lag,
        "geometric_weights": geom_weights,
        "diagnostics": _ols_diagnostics(res),
    }


def fit_ardl_uecm(
    log_y: pd.Series,
    log_X: pd.DataFrame,
    maxlag: int = 4,
    maxorder: int = 3,
    ic: str = "aic",
) -> dict[str, Any]:
    """
    Fit ARDL(p, q1..qk) on log price levels and derive the Unrestricted Error Correction Model (UECM)
    plus the Pesaran-Shin-Smith Bounds Test for cointegration.
    """
    combined = pd.concat([log_y.rename("Target"), log_X], axis=1).dropna()
    if len(combined) < 40:
        return {"status": "insufficient_data", "reason": "ARDL requires at least 40 aligned log-price observations."}

    adf_check = adf_stationarity_table(combined)
    i2_series = adf_check[adf_check["Order"] == "I(2)+"]["Series"].tolist()

    y_clean = combined["Target"].reset_index(drop=True)
    X_clean = combined.drop(columns=["Target"]).reset_index(drop=True)

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            sel = ardl_select_order(y_clean, maxlag=maxlag, exog=X_clean, maxorder=maxorder, ic=ic, trend="c")
            p = max(max(sel.ar_lags) if sel.ar_lags else 0, 1)
            dl = sel.dl_lags or {}
            order = {c: max(max(dl[c]) if dl.get(c) else 0, 1) for c in X_clean.columns}
            ardl_mod = ARDL(y_clean, p, X_clean, order, trend="c")
            ardl_res = ardl_mod.fit()
            uecm_res = UECM.from_ardl(ardl_mod).fit()
    except Exception as exc:
        return {"status": "error", "reason": f"ARDL/UECM estimation failed: {exc}"}

    params = uecm_res.params
    pvals = uecm_res.pvalues
    ect_name = "Target.L1" if "Target.L1" in params.index else params.index[1]
    ect = float(params[ect_name])
    ect_p = float(pvals[ect_name])
    half_life = float(np.log(0.5) / np.log(1.0 + ect)) if -1.0 < ect < 0.0 else np.nan

    long_run_rows = []
    for pname in params.index:
        if pname.endswith(".L1") and pname != ect_name and not pname.startswith("D."):
            var = pname[:-len(".L1")]
            lr_val = -float(params[pname]) / ect if abs(ect) > 1e-8 else np.nan
            long_run_rows.append({
                "Variable": var,
                "Long-Run Elasticity": round(lr_val, 4) if np.isfinite(lr_val) else np.nan,
                "Level Lag p-value": round(float(pvals[pname]), 4),
            })

    sr_terms = [pname for pname in params.index if pname.startswith("D.")]
    try:
        u_ci = uecm_res.conf_int(alpha=0.05)
        ci_low = np.round(u_ci.loc[sr_terms].iloc[:, 0].values, 4) if sr_terms else []
        ci_high = np.round(u_ci.loc[sr_terms].iloc[:, 1].values, 4) if sr_terms else []
    except Exception:
        ci_low = [np.nan] * len(sr_terms)
        ci_high = [np.nan] * len(sr_terms)
    short_run_df = pd.DataFrame({
        "Term": sr_terms,
        "Short-Run Coef": np.round(params[sr_terms].values, 4),
        "p-value": np.round(pvals[sr_terms].values, 4),
        "CI Lower (95%)": ci_low,
        "CI Upper (95%)": ci_high,
    })

    try:
        bt = uecm_res.bounds_test(case=3)
        f_stat = float(bt.statistic)
        crit = bt.critical_values
        i0_95 = float(crit.loc[95.0, "lower"])
        i1_95 = float(crit.loc[95.0, "upper"])
        if f_stat > i1_95:
            verdict = "Cointegrated (F > I(1) bound at 5%)"
        elif f_stat < i0_95:
            verdict = "No Cointegration (F < I(0) bound at 5%)"
        else:
            verdict = "Inconclusive (between I(0) and I(1) bounds)"
    except Exception as exc:
        f_stat, i0_95, i1_95, verdict = np.nan, np.nan, np.nan, f"Bounds test unavailable: {exc}"

    resid = ardl_res.resid
    try:
        lb_p = float(acorr_ljungbox(resid, lags=[min(10, max(1, len(resid) // 5))], return_df=True)["lb_pvalue"].iloc[-1])
    except Exception:
        lb_p = np.nan
    try:
        _, jb_p, _, _ = jarque_bera(resid)
        jb_p = float(jb_p)
    except Exception:
        jb_p = np.nan

    return {
        "status": "ok",
        "n_obs": int(len(combined)),
        "order": str(ardl_mod.ardl_order),
        "i2_warning": i2_series,
        "ect": ect,
        "ect_pvalue": ect_p,
        "half_life_bars": half_life,
        "long_run_df": pd.DataFrame(long_run_rows),
        "short_run_df": short_run_df,
        "bounds_F": f_stat,
        "bounds_I0_95": i0_95,
        "bounds_I1_95": i1_95,
        "bounds_verdict": verdict,
        "actual_series": pd.Series(ardl_res.model.endog, index=combined.index[-len(ardl_res.model.endog):]),
        "fitted_series": pd.Series(ardl_res.fittedvalues.values, index=combined.index[-len(ardl_res.fittedvalues):]),
        "diagnostics": {
            "aic": float(ardl_res.aic),
            "bic": float(ardl_res.bic),
            "r2": float(getattr(uecm_res, "rsquared", np.nan)),
            "adj_r2": float(getattr(uecm_res, "rsquared_adj", np.nan)),
            "lb_pvalue": lb_p,
            "jb_pvalue": jb_p,
        },
    }


def fit_var_analysis(
    returns: pd.DataFrame,
    maxlags: int = 8,
    ic: str = "aic",
    irf_horizon: int = 10,
) -> dict[str, Any]:
    """
    Fit Vector Autoregression (VAR) on stationary returns:
    Includes lag selection table, stability check, Granger causality matrix,
    Impulse Response Functions (IRF), and Forecast Error Variance Decomposition (FEVD).
    """
    clean = returns.dropna()
    n_vars = clean.shape[1]
    if n_vars < 2:
        return {"status": "insufficient_data", "reason": "VAR requires at least 2 series."}
    safe_maxlags = min(maxlags, max(1, (len(clean) - 10) // (n_vars + 2)))
    if len(clean) < 35 or safe_maxlags < 1:
        return {"status": "insufficient_data", "reason": "Not enough observations for VAR estimation."}

    try:
        mod = VAR(clean)
        sel = mod.select_order(maxlags=safe_maxlags)
        lag_df = pd.DataFrame({
            "AIC": sel.ics["aic"],
            "BIC": sel.ics["bic"],
            "HQIC": sel.ics["hqic"],
            "FPE": sel.ics["fpe"],
        })
        lag_df.index.name = "Lag"

        res = mod.fit(maxlags=safe_maxlags, ic=ic)
        if res.k_ar < 1:
            res = mod.fit(1)
    except Exception as exc:
        return {"status": "error", "reason": f"VAR estimation failed: {exc}"}

    is_stable = bool(res.is_stable(verbose=False))
    roots = getattr(res, "roots", np.array([]))
    max_mod = float(np.max(1.0 / np.abs(roots))) if len(roots) > 0 else np.nan

    # Pairwise Granger causality p-value matrix (row causes col)
    cols = list(clean.columns)
    gc_matrix = pd.DataFrame(np.nan, index=cols, columns=cols)
    gc_lag = min(max(res.k_ar, 1), 5)
    for caused in cols:
        for causing in cols:
            if caused == causing:
                continue
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    gc_res = grangercausalitytests(clean[[caused, causing]], maxlag=gc_lag)
                pvals = [gc_res[l][0]["ssr_ftest"][1] for l in gc_res]
                gc_matrix.loc[causing, caused] = round(float(min(pvals)), 4)
            except Exception:
                pass

    # IRF and FEVD
    irf_obj = res.irf(irf_horizon)
    orth_irfs = irf_obj.orth_irfs  # shape: (horizon+1, n_vars, n_vars) -> [h, response, impulse]
    fevd_obj = res.fevd(irf_horizon)
    fevd_decomp = fevd_obj.decomp  # shape: (n_vars, horizon, n_vars) -> [target, h, shock]

    # Residual diagnostics
    try:
        whiteness = res.test_whiteness(nlags=min(10, res.k_ar + 4))
        whiteness_p = float(whiteness.pvalue)
    except Exception:
        whiteness_p = np.nan
    try:
        norm = res.test_normality()
        norm_p = float(norm.pvalue)
    except Exception:
        norm_p = np.nan

    return {
        "status": "ok",
        "k_ar": int(res.k_ar),
        "n_obs": int(res.nobs),
        "variables": cols,
        "lag_selection": lag_df,
        "is_stable": is_stable,
        "max_eigenvalue_modulus": max_mod,
        "granger_matrix": gc_matrix,
        "orth_irfs": orth_irfs,
        "fevd_decomp": fevd_decomp,
        "irf_horizon": irf_horizon,
        "diagnostics": {
            "aic": float(res.aic),
            "bic": float(res.bic),
            "hqic": float(res.hqic),
            "whiteness_pvalue": whiteness_p,
            "normality_pvalue": norm_p,
        },
        "summary_text": str(res.summary()),
    }


def johansen_and_vecm(
    log_prices: pd.DataFrame,
    det_order: int = 0,
    k_ar_diff: int = 1,
) -> dict[str, Any]:
    """
    Run Johansen Cointegration Test on log price levels (never returns) and fit VECM if rank >= 1.
    """
    clean = log_prices.dropna()
    if clean.shape[1] < 2 or len(clean) < 40:
        return {"status": "insufficient_data", "reason": "Johansen/VECM requires at least 2 series and 40 price bars."}

    try:
        jres = coint_johansen(clean, det_order=det_order, k_ar_diff=k_ar_diff)
    except Exception as exc:
        return {"status": "error", "reason": f"Johansen test failed: {exc}"}

    n_vars = clean.shape[1]
    trace_df = pd.DataFrame({
        "Hypothesised Rank": [f"r <= {i}" for i in range(n_vars)],
        "Trace Stat": np.round(jres.lr1, 3),
        "Crit 90%": np.round(jres.cvt[:, 0], 3),
        "Crit 95%": np.round(jres.cvt[:, 1], 3),
        "Crit 99%": np.round(jres.cvt[:, 2], 3),
        "Max-Eig Stat": np.round(jres.lr2, 3),
        "Max-Eig 95%": np.round(jres.cvm[:, 1], 3),
        "Cointegrated (5%)": [bool(jres.lr1[i] > jres.cvt[i, 1]) for i in range(n_vars)],
    })

    coint_rank = 0
    for i in range(n_vars):
        if jres.lr1[i] > jres.cvt[i, 1]:
            coint_rank += 1
        else:
            break

    if coint_rank == 0:
        return {
            "status": "no_cointegration",
            "johansen_table": trace_df,
            "coint_rank": 0,
            "reason": "No cointegrating relationship found at the 5% significance level. VAR in stationary returns is preferred.",
        }

    # Cap coint_rank at n_vars - 1 for VECM estimation
    eff_rank = min(coint_rank, n_vars - 1)
    try:
        vecm_mod = VECM(clean, k_ar_diff=k_ar_diff, coint_rank=eff_rank, deterministic="co")
        vecm_res = vecm_mod.fit()
    except Exception as exc:
        return {
            "status": "error",
            "johansen_table": trace_df,
            "coint_rank": coint_rank,
            "reason": f"VECM estimation failed: {exc}",
        }

    beta_df = pd.DataFrame(
        np.round(vecm_res.beta, 4),
        index=clean.columns,
        columns=[f"Coint Vector {i + 1}" for i in range(eff_rank)],
    )
    alpha_df = pd.DataFrame(
        np.round(vecm_res.alpha, 4),
        index=clean.columns,
        columns=[f"ECM Speed {i + 1}" for i in range(eff_rank)],
    )

    return {
        "status": "ok",
        "johansen_table": trace_df,
        "coint_rank": eff_rank,
        "beta_df": beta_df,
        "alpha_df": alpha_df,
        "llf": float(np.real(vecm_res.llf)),
        "summary_text": str(vecm_res.summary()),
    }
