"""Validation tests for all 7 trading strategies, strict no-look-ahead bias, walk-forward, and GARCH(1,1)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from core.garch_model import fit_garch11
from core.trading_strategies import run_all_strategies, walk_forward_validation, _round_trip_win_rate


def _trending_series(n: int = 320, seed: int = 11) -> tuple[pd.Series, pd.Series]:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2023-01-02", periods=n)
    rets = rng.normal(0.0005, 0.015, size=n)
    close = pd.Series(100.0 * np.cumprod(1.0 + rets), index=dates, name="Close")
    vol = pd.Series(rng.integers(500_000, 2_500_000, size=n), index=dates, dtype=float)
    return close, vol


def test_all_strategies_and_cost_monotonicity() -> None:
    close, vol = _trending_series()
    for mode in ("long_only", "long_short"):
        res_low_cost = run_all_strategies(close, vol, mode=mode, cost_bps=0.0, slippage_bps=0.0)  # type: ignore[arg-type]
        res_hi_cost = run_all_strategies(close, vol, mode=mode, cost_bps=30.0, slippage_bps=20.0)  # type: ignore[arg-type]
        assert len(res_low_cost["summary"]) == 8  # 7 strategies + Buy & Hold
        for sname in res_low_cost["positions"]:
            assert res_hi_cost["results"][sname].cum_return <= res_low_cost["results"][sname].cum_return + 1e-9


def test_strict_no_lookahead_bias() -> None:
    """Perturbing prices strictly after cutoff t_cut must leave signals & strategy returns <= t_cut identical."""
    close, vol = _trending_series(n=260)
    t_cut = close.index[180]

    close_perturbed = close.copy()
    close_perturbed.loc[close.index > t_cut] *= 1.85
    vol_perturbed = vol.copy()
    vol_perturbed.loc[vol.index > t_cut] *= 3.0

    orig = run_all_strategies(close, vol, mode="long_short")
    pert = run_all_strategies(close_perturbed, vol_perturbed, mode="long_short")

    for sname in orig["positions"]:
        p1 = orig["positions"][sname].loc[:t_cut]
        p2 = pert["positions"][sname].loc[:t_cut]
        assert np.allclose(p1.values, p2.values, equal_nan=True), f"Look-ahead leak in positions of {sname}"

        r1 = orig["results"][sname].series["StrategyReturn"].loc[:t_cut]
        r2 = pert["results"][sname].series["StrategyReturn"].loc[:t_cut]
        assert np.allclose(r1.values, r2.values, equal_nan=True), f"Look-ahead leak in returns of {sname}"


def test_walk_forward_and_garch11() -> None:
    close, vol = _trending_series(n=300)
    wf = walk_forward_validation(close, vol, mode="long_only", n_splits=4)
    assert wf["status"] == "ok"
    assert len(wf["folds"]) == 4
    assert not wf["equity_curve"].empty

    rets = close.pct_change().dropna()
    import pytest
    pytest.importorskip("arch", reason="GARCH is an optional extension")
    g = fit_garch11(rets, periods_per_year=252)
    assert g["status"] == "ok"
    assert g["latest_cond_vol_ann"] > 0
    assert 0.0 <= g["persistence"] < 1.05


def test_trade_count_counts_entries_not_each_position_change() -> None:
    idx = pd.RangeIndex(6)
    # Long entry, hold, exit, short entry, hold, final open short.
    pos = pd.Series([1.0, 1.0, 0.0, -1.0, -1.0, -1.0], index=idx)
    ret = pd.Series([0.01, 0.02, 0.00, -0.01, 0.02, 0.01], index=idx)
    win_rate, trade_count = _round_trip_win_rate(ret, pos)
    assert trade_count == 2
    # Only the completed first trade is included in completed-trade win rate.
    assert win_rate == 100.0
