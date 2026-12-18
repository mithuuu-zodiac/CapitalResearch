"""Validation tests for Yahoo Finance data acquisition and cleaning audit."""
from __future__ import annotations

import os
import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LIVE_DATA_TESTS") != "1",
    reason="Live Yahoo Finance integration tests are opt-in; set RUN_LIVE_DATA_TESTS=1.",
)


from datetime import date

from core.data_acquisition import fetch_market_data
from core.data_cleaning import clean_and_audit_data


def test_live_yfinance_fetch_and_invalid_ticker_handling() -> None:
    fetch = fetch_market_data(
        tickers=["HDFCBANK.NS", "ICICIBANK.NS", "INVALID_TICKER_XYZ987"],
        benchmark="^NSEBANK",
        start_date=date(2023, 1, 1),
        end_date=date(2025, 1, 1),
        frequency="Daily",
        use_cache=True,
    )
    assert "HDFCBANK.NS" in fetch.valid_tickers
    assert "ICICIBANK.NS" in fetch.valid_tickers
    assert "INVALID_TICKER_XYZ987" in fetch.failed_tickers
    assert not fetch.benchmark_df.empty

    cleaned = clean_and_audit_data(fetch, frequency="Daily")
    assert cleaned.common_obs > 200
    assert list(cleaned.prices.columns) == ["HDFCBANK.NS", "ICICIBANK.NS"]
    assert not cleaned.quality_report.empty
    assert (cleaned.quality_report["Status"] == "Sufficient").all()


def test_weekly_and_monthly_frequencies() -> None:
    for freq in ("Weekly", "Monthly"):
        fetch = fetch_market_data(
            tickers=["SBIN.NS", "AXISBANK.NS"],
            benchmark="^NSEI",
            start_date=date(2022, 1, 1),
            end_date=date(2025, 1, 1),
            frequency=freq,  # type: ignore[arg-type]
            use_cache=True,
        )
        cleaned = clean_and_audit_data(fetch, frequency=freq)  # type: ignore[arg-type]
        assert cleaned.sufficient_portfolio
        assert cleaned.common_obs >= 24
