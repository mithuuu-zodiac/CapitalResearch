"""Comprehensive validation of the 3-worksheet institutional Excel export."""
from __future__ import annotations

import os
import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LIVE_DATA_TESTS") != "1",
    reason="Live Yahoo Finance integration tests are opt-in; set RUN_LIVE_DATA_TESTS=1.",
)


import io
from datetime import date
from pathlib import Path

import openpyxl

from config.settings import AnalysisConfig
from core.data_acquisition import fetch_market_data
from core.data_cleaning import clean_and_audit_data
from core.decision_engine import evaluate_investments
from core.excel_exporter import (
    SHEET_ECON_DEC,
    SHEET_OVERVIEW,
    SHEET_PORT_TRADE,
    build_excel_context,
    generate_three_sheet_excel,
)


def _chart_box(chart) -> tuple[int, int, int, int]:
    """Return conservative bounding box (min_col, min_row, max_col, max_row) in 1-based Excel coordinates."""
    anc = chart.anchor
    # openpyxl OneCellAnchor or TwoCellAnchor
    if hasattr(anc, "_from"):
        c0 = anc._from.col + 1
        r0 = anc._from.row + 1
    else:
        raise AssertionError(f"Unexpected chart anchor type: {type(anc)}")
    span_cols = 11 if getattr(chart, "width", 15.6) > 20.0 else 7
    span_rows = 17
    return (c0, r0, c0 + span_cols - 1, r0 + span_rows - 1)


def test_three_sheet_excel_structure_charts_formulas_and_no_overlap() -> None:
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
    names = {t: fetch.metadata[t].name for t in fetch.valid_tickers if t in fetch.metadata}
    dec_bundle = evaluate_investments(
        prices=cleaned.prices,
        volumes=cleaned.volumes,
        returns=cleaned.simple_returns,
        benchmark_returns=cleaned.benchmark_returns,
        company_names=names,
        rf=cfg.risk_free_rate,
        periods_per_year=cfg.periods_per_year,
        horizon_years=cfg.horizon_years,
        risk_appetite=cfg.risk_appetite,
        investment_amount=cfg.investment_amount,
        min_observations=cfg.min_observations,
    )

    ctx = build_excel_context(cfg=cfg, cleaned=cleaned, dec_bundle=dec_bundle, params={})
    xlsx_bytes = generate_three_sheet_excel(ctx)
    assert xlsx_bytes[:2] == b"PK"

    # Persist verified artifact inside data/ for inspection
    out_path = Path(__file__).resolve().parent.parent / "data" / "Banking_Investment_Analytics_Verified.xlsx"
    out_path.write_bytes(xlsx_bytes)

    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), data_only=False)

    # 1. Exactly 3 worksheets
    assert wb.sheetnames == [SHEET_OVERVIEW, SHEET_PORT_TRADE, SHEET_ECON_DEC]

    # 2. Expected embedded charts per sheet
    ws1, ws2, ws3 = wb[SHEET_OVERVIEW], wb[SHEET_PORT_TRADE], wb[SHEET_ECON_DEC]
    assert len(ws1._charts) == 5, f"Sheet 1 expected 5 charts, got {len(ws1._charts)}"
    assert len(ws2._charts) == 11, f"Sheet 2 expected 11 charts, got {len(ws2._charts)}"
    assert len(ws3._charts) == 9, f"Sheet 3 expected 9 charts, got {len(ws3._charts)}"

    # 3. Verify freeze panes, auto_filter, internal hyperlinks, zero formula errors, and zero overlap
    for ws in (ws1, ws2, ws3):
        assert ws.freeze_panes == "A5"
        assert ws.auto_filter.ref is not None

        # Verify Row 3 navigation hyperlinks
        links = [ws[coord].hyperlink.location for coord in ("A3", "C3", "E3") if ws[coord].hyperlink]
        assert len(links) == 3

        # Collect non-empty cell coordinates & ensure no formula error tokens
        populated_cells: set[tuple[int, int]] = set()
        formulas: list[str] = []
        for row in ws.iter_rows():
            for cell in row:
                if cell.value is not None:
                    populated_cells.add((cell.column, cell.row))
                    s = str(cell.value)
                    for err in ("#REF!", "#NAME?", "#VALUE!", "#DIV/0!", "#N/A"):
                        assert err not in s, f"Formula error {err} found in {ws.title}!{cell.coordinate}: {s}"
                    if s.startswith("="):
                        formulas.append(s)
        assert len(formulas) >= 5, f"Expected live Excel formulas on {ws.title}"

        # Check every chart box does NOT overlap populated cells or any other chart box
        boxes = [_chart_box(ch) for ch in ws._charts]
        for i, (c0, r0, c1, r1) in enumerate(boxes):
            for col in range(c0, c1 + 1):
                for row in range(r0, r1 + 1):
                    assert (col, row) not in populated_cells, (
                        f"Chart #{i+1} on '{ws.title}' overlaps populated cell ({col}, {row})"
                    )
            for j in range(i + 1, len(boxes)):
                oc0, or0, oc1, or1 = boxes[j]
                overlap_x = not (c1 < oc0 or oc1 < c0)
                overlap_y = not (r1 < or0 or or1 < r0)
                assert not (overlap_x and overlap_y), (
                    f"Chart #{i+1} overlaps Chart #{j+1} on '{ws.title}'"
                )

    # 4. Verify required section headings & numeric reconciliation
    s2_text = " ".join(str(c.value) for row in ws2.iter_rows() for c in row if c.value is not None)
    assert "SECTION A" in s2_text and "SECTION B" in s2_text and "SECTION C" in s2_text
    s3_text = " ".join(str(c.value) for row in ws3.iter_rows() for c in row if c.value is not None)
    assert "SECTION A" in s3_text and "SECTION B" in s3_text

    # Reconcile Sheet 1 Executive Summary rows with live decision_engine weights & ensure zero BUY/HOLD/SELL/AVOID verdicts
    dec_map = {d.ticker: d for d in dec_bundle["decisions"]}
    forbidden = {"BUY", "HOLD", "SELL", "AVOID"}
    for row in ws1.iter_rows(min_row=10, max_row=20):
        t = row[0].value
        if t in dec_map:
            assert abs(float(row[11].value) - float(dec_map[t].overall_score)) < 1e-6
            assert row[12].value == dec_map[t].classification
            assert all(tok not in str(row[12].value).upper() for tok in forbidden)
            assert abs(float(row[13].value) * 100.0 - float(dec_map[t].suggested_weight_pct)) < 1e-4
    for row in ws3.iter_rows():
        for cell in row:
            if isinstance(cell.value, str) and not cell.value.startswith("="):
                if cell.value in dec_map:
                    continue
                if "Aligned" in cell.value or "Models Disagree" in cell.value or "Risk Cap Exceeded" in cell.value:
                    assert all(tok not in cell.value.upper() for tok in forbidden)
