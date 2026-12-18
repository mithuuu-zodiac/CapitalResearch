"""Data alignment, missing-data audit, and quality reporting."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from config.settings import FREQUENCY_MAP, FrequencyType
from core.data_acquisition import FetchResult


@dataclass
class CleanedDataset:
    prices: pd.DataFrame
    volumes: pd.DataFrame
    simple_returns: pd.DataFrame
    log_returns: pd.DataFrame
    benchmark_prices: pd.Series
    benchmark_returns: pd.Series
    quality_report: pd.DataFrame
    common_start: pd.Timestamp | None
    common_end: pd.Timestamp | None
    common_obs: int
    sufficient_portfolio: bool
    warnings: list[str]


def clean_and_audit_data(fetch: FetchResult, frequency: FrequencyType = "Daily") -> CleanedDataset:
    """
    Align valid tickers on a common calendar, audit missing values and anomalies,
    and construct clean Close/Volume/Returns matrices without look-ahead distortion.
    """
    min_obs = int(FREQUENCY_MAP[frequency]["min_obs"])
    periods_per_year = int(FREQUENCY_MAP[frequency]["periods_per_year"])
    warnings: list[str] = []

    if fetch.failed_tickers:
        for t, msg in fetch.failed_tickers.items():
            warnings.append(f"{t}: {msg}")
    if fetch.benchmark_error:
        warnings.append(fetch.benchmark_error)

    if not fetch.ohlcv_by_ticker:
        return CleanedDataset(
            prices=pd.DataFrame(),
            volumes=pd.DataFrame(),
            simple_returns=pd.DataFrame(),
            log_returns=pd.DataFrame(),
            benchmark_prices=pd.Series(dtype=float),
            benchmark_returns=pd.Series(dtype=float),
            quality_report=pd.DataFrame(),
            common_start=None,
            common_end=None,
            common_obs=0,
            sufficient_portfolio=False,
            warnings=warnings or ["No valid ticker data available."],
        )

    # Raw outer union before alignment to accurately measure missingness per ticker
    raw_closes = pd.concat(
        {t: df["Close"] for t, df in fetch.ohlcv_by_ticker.items()},
        axis=1,
    ).sort_index()
    raw_volumes = pd.concat(
        {t: df["Volume"] if "Volume" in df.columns else pd.Series(np.nan, index=df.index)
         for t, df in fetch.ohlcv_by_ticker.items()},
        axis=1,
    ).sort_index()

    union_len = len(raw_closes)
    quality_rows: list[dict[str, Any]] = []

    for t in fetch.valid_tickers:
        meta = fetch.metadata[t]
        s_raw = raw_closes[t]
        s_valid = s_raw.dropna()
        v_valid = raw_volumes[t].dropna() if t in raw_volumes.columns else pd.Series(dtype=float)

        missing_count = int(s_raw.isna().sum())
        missing_pct = (missing_count / union_len * 100.0) if union_len > 0 else 0.0
        non_positive = int((s_valid <= 0).sum())

        r_raw = s_valid.pct_change().dropna()
        if len(r_raw) > 5 and r_raw.std() > 0:
            outliers_5s = int(((r_raw - r_raw.mean()).abs() > 5 * r_raw.std()).sum())
        else:
            outliers_5s = 0

        latest_price = float(s_valid.iloc[-1]) if len(s_valid) else np.nan
        latest_date = s_valid.index[-1].strftime("%Y-%m-%d") if len(s_valid) else "N/A"
        first_date = s_valid.index[0].strftime("%Y-%m-%d") if len(s_valid) else "N/A"
        total_ret = ((s_valid.iloc[-1] / s_valid.iloc[0]) - 1.0) * 100.0 if len(s_valid) >= 2 and s_valid.iloc[0] > 0 else np.nan
        ann_ret = (((s_valid.iloc[-1] / s_valid.iloc[0]) ** (periods_per_year / max(len(r_raw), 1))) - 1.0) * 100.0 if len(r_raw) >= 1 and s_valid.iloc[0] > 0 else np.nan
        avg_vol = float(v_valid.mean()) if len(v_valid) else 0.0
        latest_vol = float(v_valid.iloc[-1]) if len(v_valid) else 0.0
        sufficient = len(s_valid) >= min_obs

        if not sufficient:
            warnings.append(f"{t} ({meta.name}) has {len(s_valid)} bars; minimum {min_obs} recommended for {frequency} models.")

        quality_rows.append({
            "Ticker": t,
            "Company": meta.name,
            "Currency": meta.currency,
            "Latest Price": round(latest_price, 2) if np.isfinite(latest_price) else np.nan,
            "Total Return (%)": round(total_ret, 2) if np.isfinite(total_ret) else np.nan,
            "Ann. Return (%)": round(ann_ret, 2) if np.isfinite(ann_ret) else np.nan,
            "Latest Volume": int(latest_vol),
            "Avg Volume": int(avg_vol),
            "Observations": int(len(s_valid)),
            "Missing Bars": missing_count,
            "Missing (%)": round(missing_pct, 2),
            "5-Sigma Jumps": outliers_5s,
            "Invalid Prices": non_positive,
            "Start Date": first_date,
            "Last Updated": latest_date,
            "Status": "Sufficient" if sufficient else "Insufficient",
        })

    quality_df = pd.DataFrame(quality_rows)

    # Align common price panel strictly on dates where all selected valid tickers traded
    aligned_prices = raw_closes.dropna(how="any").copy()
    aligned_prices = aligned_prices[(aligned_prices > 0).all(axis=1)]
    aligned_volumes = raw_volumes.reindex(aligned_prices.index).fillna(0.0)

    simple_ret = aligned_prices.pct_change().dropna()
    log_ret = np.log(aligned_prices / aligned_prices.shift(1)).dropna()

    # Align benchmark to return dates
    if not fetch.benchmark_df.empty and "Close" in fetch.benchmark_df.columns:
        b_close = fetch.benchmark_df["Close"].reindex(aligned_prices.index).ffill().dropna()
        b_ret = b_close.pct_change().reindex(simple_ret.index).dropna()
    else:
        b_close = pd.Series(dtype=float)
        b_ret = pd.Series(dtype=float)

    common_start = aligned_prices.index[0] if not aligned_prices.empty else None
    common_end = aligned_prices.index[-1] if not aligned_prices.empty else None
    common_obs = int(len(simple_ret))

    return CleanedDataset(
        prices=aligned_prices,
        volumes=aligned_volumes,
        simple_returns=simple_ret,
        log_returns=log_ret,
        benchmark_prices=b_close,
        benchmark_returns=b_ret,
        quality_report=quality_df,
        common_start=common_start,
        common_end=common_end,
        common_obs=common_obs,
        sufficient_portfolio=common_obs >= min_obs,
        warnings=warnings,
    )
