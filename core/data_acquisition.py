"""Yahoo Finance market data acquisition with disk caching and error isolation."""
from __future__ import annotations

import hashlib
import json
import pickle
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from config.settings import BENCHMARK_PRESETS, FREQUENCY_MAP, PRESET_INDIAN_BANKS, FrequencyType

CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / ".yf_cache"
DEFAULT_CACHE_TTL_SECONDS = 6 * 3600  # 6 hours


@dataclass
class TickerMeta:
    ticker: str
    name: str
    currency: str = "INR"
    exchange: str = "Unknown"
    sector: str = "Financial Services"


@dataclass
class FetchResult:
    ohlcv_by_ticker: dict[str, pd.DataFrame]
    benchmark_df: pd.DataFrame
    benchmark_ticker: str
    benchmark_name: str
    metadata: dict[str, TickerMeta]
    valid_tickers: list[str]
    failed_tickers: dict[str, str] = field(default_factory=dict)
    fetched_at: datetime = field(default_factory=datetime.now)
    from_cache: bool = False
    benchmark_error: str | None = None


def _normalize_ticker(t: str) -> str:
    return t.strip().upper()


def _parse_single_download(df: pd.DataFrame, ticker: str) -> pd.DataFrame:
    """Extract standard OHLCV columns from yfinance DataFrame regardless of MultiIndex layout."""
    if df is None or df.empty:
        return pd.DataFrame()

    if isinstance(df.columns, pd.MultiIndex):
        lvl0 = set(df.columns.get_level_values(0))
        lvl1 = set(df.columns.get_level_values(1))
        if ticker in lvl0:
            sub = df[ticker].copy()
        elif ticker in lvl1:
            sub = df.xs(ticker, axis=1, level=1).copy()
        else:
            # Single ticker wrapped in MultiIndex
            sub = df.droplevel(1, axis=1).copy() if len(lvl0) <= 6 else pd.DataFrame()
    else:
        sub = df.copy()

    if sub.empty:
        return pd.DataFrame()

    sub.columns = [str(c).strip().title() for c in sub.columns]
    expected = [c for c in ["Open", "High", "Low", "Close", "Volume"] if c in sub.columns]
    if "Close" not in expected:
        return pd.DataFrame()

    sub = sub[expected].copy()
    sub.index = pd.to_datetime(sub.index).tz_localize(None)
    sub = sub[~sub.index.duplicated(keep="last")].sort_index()
    # Drop completely empty rows
    sub = sub.dropna(subset=["Close"])
    return sub


def _resolve_ticker_metadata(ticker: str) -> TickerMeta:
    """Fetch company metadata defensively; never fail if Yahoo .info is rate-limited."""
    fallback_name = PRESET_INDIAN_BANKS.get(ticker) or BENCHMARK_PRESETS.get(ticker) or ticker
    try:
        import yfinance as yf
    except ImportError:
        default_ccy = "INR" if ticker.endswith((".NS", ".BO")) or ticker in ("^NSEBANK", "^NSEI", "^BSESN") else "USD"
        return TickerMeta(ticker=ticker, name=fallback_name, currency=default_ccy)
    default_ccy = "INR" if ticker.endswith((".NS", ".BO")) or ticker in ("^NSEBANK", "^NSEI", "^BSESN") else "USD"
    try:
        tk = yf.Ticker(ticker)
        info: dict[str, Any] = {}
        try:
            info = tk.get_info() or {}
        except Exception:
            try:
                info = tk.info or {}
            except Exception:
                info = {}
        name = str(info.get("shortName") or info.get("longName") or fallback_name).strip()
        currency = str(info.get("currency") or default_ccy).strip()
        exchange = str(info.get("exchange") or info.get("fullExchangeName") or "Yahoo Finance").strip()
        sector = str(info.get("sector") or ("Index" if ticker.startswith("^") else "Equities")).strip()
        return TickerMeta(ticker=ticker, name=name, currency=currency, exchange=exchange, sector=sector)
    except Exception:
        return TickerMeta(ticker=ticker, name=fallback_name, currency=default_ccy)


def _cache_path(key: str) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return CACHE_DIR / f"{key}.pkl"


def _make_cache_key(
    tickers: list[str],
    benchmark: str,
    start_date: date,
    end_date: date,
    frequency: FrequencyType,
) -> str:
    payload = {
        "tickers": [_normalize_ticker(t) for t in tickers],
        "benchmark": _normalize_ticker(benchmark),
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
        "freq": frequency,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:20]


def fetch_market_data(
    tickers: list[str],
    benchmark: str,
    start_date: date,
    end_date: date,
    frequency: FrequencyType = "Daily",
    use_cache: bool = True,
    cache_ttl_seconds: int = DEFAULT_CACHE_TTL_SECONDS,
) -> FetchResult:
    """
    Download historical OHLCV market data from Yahoo Finance.

    Handles invalid tickers, single vs multi-ticker layouts, API errors, and
    benchmark errors independently without crashing or fabricating numbers.
    """
    try:
        import yfinance as yf
    except ImportError:
        yf = None

    clean_tickers = []
    seen = set()
    for t in tickers:
        nt = _normalize_ticker(t)
        if nt and nt not in seen:
            clean_tickers.append(nt)
            seen.add(nt)

    bench = _normalize_ticker(benchmark) if benchmark else "^NSEBANK"
    interval = str(FREQUENCY_MAP[frequency]["interval"])

    cache_key = _make_cache_key(clean_tickers, bench, start_date, end_date, frequency)
    cpath = _cache_path(cache_key)

    if use_cache and cpath.exists():
        age = datetime.now().timestamp() - cpath.stat().st_mtime
        if age <= cache_ttl_seconds:
            try:
                with open(cpath, "rb") as fh:
                    cached: FetchResult = pickle.load(fh)
                    cached.from_cache = True
                    return cached
            except Exception:
                pass

    if yf is None:
        failed = {t: "Market-data provider dependency is missing. Install requirements.txt (yfinance)." for t in clean_tickers}
        bench_meta = _resolve_ticker_metadata(bench)
        return FetchResult(
            ohlcv_by_ticker={}, benchmark_df=pd.DataFrame(), benchmark_ticker=bench,
            benchmark_name=bench_meta.name, metadata={}, valid_tickers=[],
            failed_tickers=failed, fetched_at=datetime.now(), from_cache=False,
            benchmark_error="Market-data provider dependency is missing. Install requirements.txt (yfinance).",
        )

    # yfinance end is exclusive; add 1 day so end_date is included
    dl_end = (end_date + timedelta(days=1)).isoformat()
    dl_start = start_date.isoformat()

    ohlcv_by_ticker: dict[str, pd.DataFrame] = {}
    failed_tickers: dict[str, str] = {}
    metadata: dict[str, TickerMeta] = {}

    if clean_tickers:
        try:
            raw = yf.download(
                tickers=clean_tickers,
                start=dl_start,
                end=dl_end,
                interval=interval,
                auto_adjust=True,
                group_by="ticker",
                progress=False,
                threads=True,
            )
        except Exception as exc:
            raw = pd.DataFrame()
            for t in clean_tickers:
                failed_tickers[t] = f"Yahoo Finance API request failed: {exc}"

        if not failed_tickers:
            for t in clean_tickers:
                parsed = _parse_single_download(raw, t)
                if parsed.empty:
                    # Fallback individual fetch in case batch download masked a valid symbol
                    try:
                        single_raw = yf.download(
                            tickers=t,
                            start=dl_start,
                            end=dl_end,
                            interval=interval,
                            auto_adjust=True,
                            progress=False,
                        )
                        parsed = _parse_single_download(single_raw, t)
                    except Exception as exc:
                        failed_tickers[t] = f"Download error: {exc}"
                        continue

                if parsed.empty:
                    failed_tickers[t] = "No historical data returned (invalid ticker or empty date range)."
                else:
                    ohlcv_by_ticker[t] = parsed
                    metadata[t] = _resolve_ticker_metadata(t)

    # Fetch benchmark independently
    benchmark_df = pd.DataFrame()
    benchmark_error: str | None = None
    try:
        b_raw = yf.download(
            tickers=bench,
            start=dl_start,
            end=dl_end,
            interval=interval,
            auto_adjust=True,
            progress=False,
        )
        benchmark_df = _parse_single_download(b_raw, bench)
        if benchmark_df.empty:
            benchmark_error = f"No data returned for benchmark '{bench}'."
    except Exception as exc:
        benchmark_error = f"Benchmark '{bench}' fetch error: {exc}"

    bench_meta = _resolve_ticker_metadata(bench)
    result = FetchResult(
        ohlcv_by_ticker=ohlcv_by_ticker,
        benchmark_df=benchmark_df,
        benchmark_ticker=bench,
        benchmark_name=bench_meta.name,
        metadata=metadata,
        valid_tickers=list(ohlcv_by_ticker.keys()),
        failed_tickers=failed_tickers,
        fetched_at=datetime.now(),
        from_cache=False,
        benchmark_error=benchmark_error,
    )

    if use_cache and ohlcv_by_ticker:
        try:
            with open(cpath, "wb") as fh:
                pickle.dump(result, fh)
        except Exception:
            pass

    return result
