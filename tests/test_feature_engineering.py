"""Regression tests for causal technical indicators and portfolio drawdown accounting."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from core.feature_engineering import compute_drawdowns, compute_wilder_rsi


def test_drawdown_counts_first_period_loss_from_initial_capital() -> None:
    returns = pd.Series([-0.05, 0.10, -0.02], index=pd.date_range("2026-01-01", periods=3))
    drawdown, max_drawdown = compute_drawdowns(returns)

    assert np.isclose(drawdown.iloc[0], -0.05)
    assert np.isclose(drawdown.iloc[1], 0.0)
    assert np.isclose(drawdown.iloc[2], -0.02)
    assert np.isclose(max_drawdown, -0.05)


def test_drawdown_supports_multiple_assets() -> None:
    returns = pd.DataFrame({
        "BANK_A": [-0.04, 0.02, 0.01],
        "BANK_B": [0.01, -0.06, 0.02],
    })
    drawdown, max_drawdown = compute_drawdowns(returns)

    assert np.isclose(max_drawdown["BANK_A"], -0.04)
    assert np.isclose(max_drawdown["BANK_B"], -0.06)
    assert np.isclose(drawdown.loc[0, "BANK_A"], -0.04)
    assert np.isclose(drawdown.loc[1, "BANK_B"], -0.06)


def test_rsi_handles_monotonic_rising_falling_and_flat_series() -> None:
    rising = compute_wilder_rsi(pd.Series([100.0, 101.0, 102.0, 103.0]), period=2)
    falling = compute_wilder_rsi(pd.Series([103.0, 102.0, 101.0, 100.0]), period=2)
    flat = compute_wilder_rsi(pd.Series([100.0, 100.0, 100.0, 100.0]), period=2)

    assert np.isclose(rising.iloc[-1], 100.0)
    assert np.isclose(falling.iloc[-1], 0.0)
    assert np.isclose(flat.iloc[-1], 50.0)


def test_rsi_rejects_non_positive_period() -> None:
    with pytest.raises(ValueError, match="positive integer"):
        compute_wilder_rsi(pd.Series([100.0, 101.0]), period=0)
