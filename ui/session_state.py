"""Centralized Streamlit session state & cached analytical bridges."""
from __future__ import annotations

from datetime import date
from typing import Any

import streamlit as st

from config.settings import AnalysisConfig
from core.data_acquisition import FetchResult, fetch_market_data
from core.data_cleaning import CleanedDataset, clean_and_audit_data
from core.decision_engine import evaluate_investments


@st.cache_data(ttl=3600, max_entries=32, show_spinner=False)
def cached_fetch_and_clean(
    tickers_tuple: tuple[str, ...],
    benchmark: str,
    start_iso: str,
    end_iso: str,
    frequency: str,
    force_refresh: bool = False,
    cache_version: int = 0,
) -> tuple[FetchResult, CleanedDataset]:
    """Cached market fetch + audit so switching pages never re-hits Yahoo Finance unnecessarily."""
    fetch = fetch_market_data(
        tickers=list(tickers_tuple),
        benchmark=benchmark,
        start_date=date.fromisoformat(start_iso),
        end_date=date.fromisoformat(end_iso),
        frequency=frequency,  # type: ignore[arg-type]
        use_cache=True,
        force_refresh=force_refresh,
    )
    cleaned = clean_and_audit_data(fetch, frequency=frequency)  # type: ignore[arg-type]
    return fetch, cleaned


def init_session_state() -> None:
    """Initialize global config, theme, navigation, and auto-load default dataset on first visit."""
    if "config" not in st.session_state:
        st.session_state["config"] = AnalysisConfig()
    if "theme_mode" not in st.session_state:
        st.session_state["theme_mode"] = "dark"
    if "nav_page" not in st.session_state:
        qp = st.query_params.get("page", "Home")
        st.session_state["nav_page"] = qp if qp in (
            "Home",
            "Portfolio Analytics",
            "Algorithmic Trading",
            "Econometrics",
            "Investment Insights",
            "Reports",
        ) else "Home"
    if "custom_pillar_weights" not in st.session_state:
        st.session_state["custom_pillar_weights"] = None
    if "fetch_bundle" not in st.session_state:
        refresh_active_dataset()


def refresh_active_dataset(force_network: bool = False) -> None:
    """Fetch & clean dataset for the active AnalysisConfig and store in session_state."""
    cfg: AnalysisConfig = st.session_state["config"]
    if force_network:
        # Use a new cache namespace for this session without clearing the
        # shared cache entries used by other Streamlit users.
        st.session_state["market_data_cache_version"] = int(
            st.session_state.get("market_data_cache_version", 0)
        ) + 1

    fetch, cleaned = cached_fetch_and_clean(
        tuple(cfg.tickers),
        cfg.benchmark_ticker,
        cfg.start_date.isoformat(),
        cfg.end_date.isoformat(),
        cfg.frequency,
        force_network,
        int(st.session_state.get("market_data_cache_version", 0)),
    )
    st.session_state["fetch_bundle"] = {"fetch": fetch, "cleaned": cleaned}
    # Invalidate downstream decision cache when data changes
    st.session_state.pop("decision_cache_key", None)
    st.session_state.pop("decision_bundle", None)


def get_active_data() -> tuple[AnalysisConfig, FetchResult, CleanedDataset]:
    cfg: AnalysisConfig = st.session_state["config"]
    bundle = st.session_state.get("fetch_bundle")
    if bundle is None:
        refresh_active_dataset()
        bundle = st.session_state["fetch_bundle"]
    return cfg, bundle["fetch"], bundle["cleaned"]


def get_decision_bundle(custom_weights: dict[str, float] | None = None) -> dict[str, Any]:
    """Compute or return cached Decision Engine results aligned with active config + custom weights."""
    cfg, fetch, cleaned = get_active_data()
    w_key = str(sorted((custom_weights or {}).items()))
    cache_key = f"{cfg.hash_key()}:{w_key}"

    if st.session_state.get("decision_cache_key") == cache_key and "decision_bundle" in st.session_state:
        return st.session_state["decision_bundle"]

    company_names = {t: fetch.metadata[t].name for t in fetch.valid_tickers if t in fetch.metadata}
    res = evaluate_investments(
        prices=cleaned.prices,
        volumes=cleaned.volumes,
        returns=cleaned.simple_returns,
        benchmark_returns=cleaned.benchmark_returns,
        company_names=company_names,
        rf=cfg.risk_free_rate,
        periods_per_year=cfg.periods_per_year,
        horizon_years=cfg.horizon_years,
        risk_appetite=cfg.risk_appetite,
        investment_amount=cfg.investment_amount,
        min_observations=cfg.min_observations,
        custom_pillar_weights=custom_weights,
    )
    st.session_state["decision_cache_key"] = cache_key
    st.session_state["decision_bundle"] = res
    return res
