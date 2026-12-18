"""Validation test for the strict JSON payload builder consumed by the React + Motion terminal."""
from __future__ import annotations

import os
import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LIVE_DATA_TESTS") != "1",
    reason="Live Yahoo Finance integration tests are opt-in; set RUN_LIVE_DATA_TESTS=1.",
)


import json
from datetime import date

from config.settings import AnalysisConfig
from core.data_acquisition import fetch_market_data
from core.data_cleaning import clean_and_audit_data
from core.payload_builder import build_full_payload


def test_full_payload_strict_json_for_core_banks() -> None:
    cfg = AnalysisConfig(
        tickers=["KOTAKBANK.NS", "ICICIBANK.NS", "HDFCBANK.NS", "AXISBANK.NS"],
        start_date=date(2023, 1, 1),
        end_date=date(2025, 1, 1),
        frequency="Daily",
    )
    fetch = fetch_market_data(
        tickers=cfg.tickers,
        benchmark=cfg.benchmark_ticker,
        start_date=cfg.start_date,
        end_date=cfg.end_date,
        frequency=cfg.frequency,
        use_cache=True,
    )
    cleaned = clean_and_audit_data(fetch, frequency=cfg.frequency)
    payload = build_full_payload(cfg=cfg, fetch=fetch, cleaned=cleaned, params={})

    # Strict JSON check: allow_nan=False raises ValueError on any NaN/Inf leak
    serialized = json.dumps(payload, allow_nan=False)
    assert len(serialized) > 10_000
    assert payload["home"]["valid_tickers"] == ["KOTAKBANK.NS", "ICICIBANK.NS", "HDFCBANK.NS", "AXISBANK.NS"]
    assert payload["portfolio"]["status"] == "ok"
    assert payload["trading"]["status"] == "ok"
    assert payload["econometrics"]["status"] == "ok"
    assert payload["decision"]["status"] == "ok"
    assert len(payload["decision"]["decisions"]) == 4
