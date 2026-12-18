"""Validation tests for portfolio optimisation, risk decomposition, goal programming, and Markov chains."""
from __future__ import annotations

import numpy as np
import pandas as pd

from core.portfolio_optimization import (
    compute_efficient_frontier,
    equal_weight_portfolio,
    exploratory_metrics,
    goal_programming_allocation,
    markov_regime_analysis,
    max_return_constrained_portfolio,
    max_sharpe_portfolio,
    mean_reversion_portfolio,
    min_variance_portfolio,
    portfolio_risk_report,
    _normalize_weights,
)


def _synthetic_market(n: int = 400, seed: int = 7) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2023-01-02", periods=n)
    cov = np.array([
        [0.00025, 0.00010, 0.00005, 0.00008],
        [0.00010, 0.00035, 0.00008, 0.00012],
        [0.00005, 0.00008, 0.00018, 0.00004],
        [0.00008, 0.00012, 0.00004, 0.00045],
    ])
    mu = np.array([0.0006, 0.0008, 0.00045, 0.00095])
    rets_arr = rng.multivariate_normal(mu, cov, size=n)
    cols = ["BANK_A", "BANK_B", "BANK_C", "BANK_D"]
    rets = pd.DataFrame(rets_arr, index=dates, columns=cols)
    prices = 100.0 * (1.0 + rets).cumprod()
    return prices, rets


def test_all_optimisers_sum_to_one_and_consistency() -> None:
    prices, rets = _synthetic_market()
    rf = 0.065
    ppy = 252

    exp_df = exploratory_metrics(rets, rf=rf, periods_per_year=ppy)
    assert exp_df.shape[0] == 4

    eq = equal_weight_portfolio(rets, rf=rf, periods_per_year=ppy)
    mv = min_variance_portfolio(rets, rf=rf, periods_per_year=ppy)
    ms = max_sharpe_portfolio(rets, rf=rf, periods_per_year=ppy)
    mr_c = max_return_constrained_portfolio(rets, target_ann_vol=0.25, rf=rf, periods_per_year=ppy)
    mrev = mean_reversion_portfolio(prices, rets, rf=rf, periods_per_year=ppy)

    for alloc in (eq, mv, ms, mr_c, mrev):
        assert np.isclose(alloc.weights.sum(), 1.0, atol=1e-6)
        assert (alloc.weights >= -1e-9).all()

    assert mv.ann_vol <= eq.ann_vol + 1e-4
    assert ms.sharpe >= eq.sharpe - 1e-3

    ef = compute_efficient_frontier(rets, rf=rf, periods_per_year=ppy, n_points=15)
    assert len(ef) >= 10
    assert (ef["Volatility (%)"] > 0).all()


def test_risk_decomposition_goal_programming_and_markov() -> None:
    _, rets = _synthetic_market()
    ms = max_sharpe_portfolio(rets, rf=0.065, periods_per_year=252)
    rep = portfolio_risk_report(rets, ms.weights, rf=0.065, periods_per_year=252)
    rc = rep["contributions"]

    assert np.isclose(rc["Weight (%)"].sum(), 100.0, atol=1e-4)
    assert np.isclose(rc["Risk Share (%)"].sum(), 100.0, atol=1e-4)
    assert rep["summary"]["Diversification Ratio"] >= 1.0 - 1e-6

    gp = goal_programming_allocation(rets, risk_appetite="Moderate")
    assert np.isclose(gp["allocation"].weights.sum(), 1.0, atol=1e-6)
    assert len(gp["goal_audit"]) == 4

    mk = markov_regime_analysis(rets["BANK_A"], periods_per_year=252)
    assert mk["status"] == "ok"
    row_sums = mk["transition_matrix"].sum(axis=1).values
    assert np.allclose(row_sums, np.ones(3), atol=1e-6)
    assert np.isclose(mk["stationary_distribution"].sum(), 1.0, atol=1e-6)


def test_capped_simplex_projection_and_invalid_cap() -> None:
    w = _normalize_weights(np.array([0.98, 0.01, 0.005, 0.005]), max_weight=0.40)
    assert np.isclose(w.sum(), 1.0, atol=1e-9)
    assert np.all(w >= 0.0)
    assert np.all(w <= 0.40 + 1e-9)
    import pytest
    with pytest.raises(ValueError):
        _normalize_weights(np.array([0.5, 0.5]), max_weight=0.40)


def test_markov_regime_does_not_backfill_warmup() -> None:
    _, rets = _synthetic_market(n=500)
    result = markov_regime_analysis(rets["BANK_A"], periods_per_year=252, vol_window=20)
    assert result["status"] == "ok"
    assert result["state_series"].index[0] > rets.index[0]
    assert result["state_series"].index.is_monotonic_increasing
