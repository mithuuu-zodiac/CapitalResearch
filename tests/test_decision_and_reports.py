"""Validation tests for dynamic Decision Engine (zero hardcoding), reporting, and SQLite persistence."""
from __future__ import annotations

import numpy as np
import pandas as pd

from config.settings import AnalysisConfig
from core.decision_engine import evaluate_investments
from core.reporting import export_excel_report, export_pdf_report
from core.storage import delete_analysis, list_analyses, load_analysis, save_analysis


def _sample_universe(n: int = 220, seed: int = 99) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.Series]:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2023-01-02", periods=n)
    r_a = rng.normal(0.0010, 0.010, size=n)  # High Sharpe, low vol
    r_b = rng.normal(-0.0004, 0.026, size=n)  # Negative return, high vol
    r_c = rng.normal(0.0004, 0.016, size=n)
    rets = pd.DataFrame({"AAA": r_a, "BBB": r_b, "CCC": r_c}, index=dates)
    prices = 100.0 * (1.0 + rets).cumprod()
    vols = pd.DataFrame(rng.integers(200_000, 1_000_000, size=(n, 3)), index=dates, columns=rets.columns, dtype=float)
    bench = pd.Series(rng.normal(0.0004, 0.012, size=n), index=dates, name="BENCH")
    return prices, vols, rets, bench


def test_decision_engine_no_hardcoding_and_insufficient_data() -> None:
    prices, vols, rets, bench = _sample_universe()
    names = {"AAA": "Alpha", "BBB": "Beta", "CCC": "Gamma"}

    res1 = evaluate_investments(prices, vols, rets, bench, names, risk_appetite="Moderate", min_observations=60)
    assert res1["status"] == "ok"
    scores1 = {d.ticker: d.overall_score for d in res1["decisions"]}

    # Rename tickers to arbitrary labels -> scores MUST be identical (proves zero hardcoded ticker bias)
    rename_map = {"AAA": "HDFCBANK.NS", "BBB": "YESBANK.NS", "CCC": "SBIN.NS"}
    res2 = evaluate_investments(
        prices.rename(columns=rename_map),
        vols.rename(columns=rename_map),
        rets.rename(columns=rename_map),
        bench,
        {"HDFCBANK.NS": "Alpha", "YESBANK.NS": "Beta", "SBIN.NS": "Gamma"},
        risk_appetite="Moderate",
        min_observations=60,
    )
    scores2 = {d.ticker: d.overall_score for d in res2["decisions"]}
    assert scores1["AAA"] == scores2["HDFCBANK.NS"]
    assert scores1["BBB"] == scores2["YESBANK.NS"]
    assert scores1["AAA"] > scores1["BBB"]

    # Check 5-part evidence & sensitivity matrix present, and zero BUY/HOLD/SELL/AVOID verdicts
    top_d = res1["decisions"][0]
    assert len(top_d.what_models_found) >= 3
    assert len(top_d.influencing_metrics) == 5
    assert len(top_d.appetite_sensitivity) == 3

    forbidden = {"BUY", "HOLD", "SELL", "AVOID"}
    for d in res1["decisions"]:
        assert all(tok not in str(d.classification).upper() for tok in forbidden)
        for val in d.appetite_sensitivity["Model Status"]:
            assert all(tok not in str(val).upper() for tok in forbidden)
    for val in res1["summary_table"]["Model Status"]:
        assert all(tok not in str(val).upper() for tok in forbidden)

    # Insufficient data handling
    res_short = evaluate_investments(prices.iloc[:25], vols.iloc[:25], rets.iloc[:25], bench.iloc[:25], names, min_observations=60)
    assert res_short["status"] == "insufficient_data"
    assert all(d.classification == "INSUFFICIENT DATA" for d in res_short["decisions"])


def test_excel_pdf_exports_and_sqlite_roundtrip() -> None:
    prices, vols, rets, bench = _sample_universe()
    names = {"AAA": "Alpha", "BBB": "Beta", "CCC": "Gamma"}
    dec = evaluate_investments(prices, vols, rets, bench, names)

    cfg = AnalysisConfig(tickers=["AAA", "BBB", "CCC"])
    bundle = {
        "config": cfg,
        "prices": prices,
        "quality_df": pd.DataFrame([{"Ticker": "AAA", "Status": "Sufficient"}]),
        "exploratory_df": pd.DataFrame([{"Asset": "AAA", "Sharpe Ratio": 1.2}]),
        "portfolio_comp_df": pd.DataFrame([{"Portfolio": "Max Sharpe", "Sharpe Ratio": 1.3}]),
        "weights_df": pd.DataFrame([{"AAA": 50.0, "BBB": 20.0, "CCC": 30.0}], index=["Max Sharpe"]),
        "algo_summary_df": pd.DataFrame([{"Strategy": "SMA 12/26", "Sharpe Ratio": 0.8}]),
        "garch_summary_df": pd.DataFrame([{"Ticker": "AAA", "Latest Cond. Vol (%)": 16.0}]),
        "decisions": dec["decisions"],
        "decisions_df": dec["summary_table"],
        "sensitivity_df": dec["decisions"][0].appetite_sensitivity,
    }

    xlsx_bytes = export_excel_report(bundle)
    assert xlsx_bytes[:2] == b"PK" and len(xlsx_bytes) > 3000

    pdf_bytes = export_pdf_report(bundle)
    assert pdf_bytes[:4] == b"%PDF" and len(pdf_bytes) > 5000

    rid = save_analysis("Pytest Snapshot", cfg.to_dict(), dec["summary_table"], dec["decisions"])
    listed = list_analyses()
    assert rid in listed["ID"].tolist()
    loaded = load_analysis(rid)
    assert loaded is not None and loaded["label"] == "Pytest Snapshot"
    delete_analysis(rid)
