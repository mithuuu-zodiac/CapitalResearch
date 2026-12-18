"""Validation tests for DLM, Koyck, ARDL/UECM, VAR, and Johansen/VECM."""
from __future__ import annotations

import numpy as np
import pandas as pd

from core.econometrics import (
    adf_stationarity_table,
    fit_ardl_uecm,
    fit_koyck_dlm,
    fit_restricted_almon_dlm,
    fit_unrestricted_dlm,
    fit_var_analysis,
    johansen_and_vecm,
)


def _cointegrated_system(n: int = 240, seed: int = 21) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2023-01-02", periods=n)
    rw = np.cumsum(rng.normal(0.0005, 0.012, size=n))
    x1 = 4.6 + rw + rng.normal(0, 0.005, size=n)
    x2 = 4.8 + 0.9 * rw + rng.normal(0, 0.015, size=n)
    x3 = 5.0 + 0.7 * rw + rng.normal(0, 0.018, size=n)
    log_p = pd.DataFrame({"X1": x1, "X2": x2, "X3": x3}, index=dates)
    rets = log_p.diff().dropna()
    return log_p, rets


def test_dlm_koyck_and_ardl() -> None:
    log_p, rets = _cointegrated_system()
    adf_df = adf_stationarity_table(log_p)
    assert len(adf_df) == 3

    u = fit_unrestricted_dlm(rets["X2"], rets["X1"], max_lags=4)
    r = fit_restricted_almon_dlm(rets["X2"], rets["X1"], max_lags=4, poly_degree=2)
    k = fit_koyck_dlm(rets["X2"], rets["X1"])
    assert u["status"] == "ok" and r["status"] == "ok" and k["status"] == "ok"
    assert np.isfinite(r["f_stat_vs_unrestricted"])

    ardl = fit_ardl_uecm(log_p["X2"], log_p[["X1", "X3"]], maxlag=3, maxorder=2)
    assert ardl["status"] == "ok"
    assert ardl["ect"] < 0  # Error-correction toward cointegrating equilibrium


def test_var_fevd_and_johansen_vecm() -> None:
    log_p, rets = _cointegrated_system()
    var_res = fit_var_analysis(rets, maxlags=5, ic="aic", irf_horizon=8)
    assert var_res["status"] == "ok"
    assert var_res["is_stable"]
    # FEVD shares sum to 1.0 across shock sources for each target & horizon
    fevd = var_res["fevd_decomp"]
    assert np.allclose(fevd.sum(axis=2), 1.0, atol=1e-6)

    jv = johansen_and_vecm(log_p, det_order=0, k_ar_diff=1)
    assert "johansen_table" in jv
    assert jv["status"] in ("ok", "no_cointegration")
