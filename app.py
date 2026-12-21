"""Banking & Investment Analytics — Streamlit Host for Custom React + Motion Terminal."""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(
    page_title="CapitalResearch | Financial Intelligence & Analytics",
    page_icon="assets/capitalresearch-favicon.svg",
    layout="wide",
    initial_sidebar_state="collapsed",
)

from config.settings import AnalysisConfig, default_start_date
from core.payload_builder import build_full_payload, generate_report_exports
from core.storage import delete_analysis, save_analysis
from ui.session_state import get_active_data, get_decision_bundle, init_session_state, refresh_active_dataset

FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"
_banking_terminal = components.declare_component("banking_terminal", path=str(FRONTEND_DIST))


def _inject_host_chrome() -> None:
    st.html(
        """
        <style>
          html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
            margin: 0 !important;
            padding: 0 !important;
            overflow-x: hidden !important;
            overflow-y: auto !important;
            min-height: 100% !important;
            background: #14171D !important;
          }
          [data-testid="stSidebar"],
          [data-testid="stSidebarCollapsedControl"],
          [data-testid="stHeader"],
          [data-testid="stToolbar"],
          [data-testid="stDecoration"],
          #MainMenu,
          footer {
            display: none !important;
          }
          .stMainBlockContainer,
          [data-testid="stMainBlockContainer"],
          .block-container,
          [data-testid="stElementContainer"] {
            padding: 0 !important;
            margin: 0 !important;
            max-width: 100% !important;
            width: 100% !important;
          }
          iframe[title*="banking_terminal"] {
            position: relative !important;
            display: block !important;
            width: 100% !important;
            min-width: 100% !important;
            border: none !important;
            z-index: 1 !important;
          }
        </style>
        """
    )


def _ensure_state() -> None:
    init_session_state()
    if "module_params" not in st.session_state:
        st.session_state["module_params"] = {
            "portfolio": {},
            "trading": {},
            "econometrics": {},
        }
    if "reports_cache" not in st.session_state:
        st.session_state["reports_cache"] = None
    if "loaded_snapshot_id" not in st.session_state:
        st.session_state["loaded_snapshot_id"] = None
    if "last_req_id" not in st.session_state:
        st.session_state["last_req_id"] = None
    if "ui_active_page" not in st.session_state:
        st.session_state["ui_active_page"] = "Home"
    if "payload_cache_key" not in st.session_state:
        st.session_state["payload_cache_key"] = None
    if "payload_cache" not in st.session_state:
        st.session_state["payload_cache"] = None
    if "payload_cache_version" not in st.session_state:
        st.session_state["payload_cache_version"] = 0


def _handle_event(event: Any) -> bool:
    """Process one unique action from the React frontend; return True if handled."""
    if not isinstance(event, dict) or not event.get("action"):
        return False
    req_id = event.get("reqId")
    if req_id and req_id == st.session_state.get("last_req_id"):
        return False
    st.session_state["last_req_id"] = req_id

    action = str(event["action"])
    data = event.get("payload") or {}

    if action in ("fetch_data", "force_refresh_data"):
        tickers = [str(t).strip().upper() for t in data.get("tickers", []) if str(t).strip()]
        if tickers:
            st.session_state["config"] = AnalysisConfig(
                tickers=tickers,
                start_date=date.fromisoformat(str(data["start_date"])),
                end_date=date.fromisoformat(str(data["end_date"])),
                frequency=data.get("frequency", "Daily"),
                benchmark_ticker=str(data.get("benchmark_ticker", "^NSEBANK")).strip().upper() or "^NSEBANK",
                horizon_years=1 if int(data.get("horizon_years", 5)) == 1 else 5,
                risk_appetite=data.get("risk_appetite", "Moderate"),
                investment_amount=float(data.get("investment_amount", 1_000_000.0)),
                risk_free_rate=float(data.get("risk_free_rate", 0.065)),
            )
            refresh_active_dataset(force_network=(action == "force_refresh_data"))
            st.session_state["reports_cache"] = None
            st.session_state["ui_active_page"] = "Home"
            return True

    elif action == "reset_banks":
        st.session_state["config"] = AnalysisConfig(start_date=default_start_date(years=5))
        refresh_active_dataset(force_network=False)
        st.session_state["reports_cache"] = None
        st.session_state["ui_active_page"] = "Home"
        return True

    elif action == "update_portfolio_params":
        st.session_state["module_params"]["portfolio"] = dict(data)
        st.session_state["ui_active_page"] = "Portfolio Analytics"
        return True

    elif action == "update_trading_params":
        st.session_state["module_params"]["trading"] = dict(data)
        st.session_state["ui_active_page"] = "Algorithmic Trading"
        return True

    elif action == "update_econ_params":
        st.session_state["module_params"]["econometrics"] = dict(data)
        st.session_state["ui_active_page"] = "Econometrics"
        return True

    elif action == "build_reports":
        cfg, _, cleaned = get_active_data()
        dec_bundle = get_decision_bundle(None)
        st.session_state["reports_cache"] = generate_report_exports(
            cfg,
            cleaned,
            dec_bundle,
            params=st.session_state.get("module_params"),
        )
        st.session_state["ui_active_page"] = "Reports"
        return True

    elif action == "save_snapshot":
        cfg, _, _ = get_active_data()
        dec_bundle = get_decision_bundle(None)
        label = str(data.get("label", "")).strip() or f"{cfg.risk_appetite} {cfg.horizon_years}Y"
        rid = save_analysis(label, cfg.to_dict(), dec_bundle["summary_table"], dec_bundle["decisions"])
        st.session_state["loaded_snapshot_id"] = rid
        st.session_state["payload_cache_version"] += 1
        st.session_state["ui_active_page"] = "Reports"
        return True

    elif action == "inspect_snapshot":
        st.session_state["loaded_snapshot_id"] = int(data.get("id", 0))
        st.session_state["payload_cache_version"] += 1
        st.session_state["ui_active_page"] = "Reports"
        return True

    elif action == "delete_snapshot":
        rid = int(data.get("id", 0))
        if rid > 0:
            delete_analysis(rid)
            if st.session_state.get("loaded_snapshot_id") == rid:
                st.session_state["loaded_snapshot_id"] = None
            st.session_state["payload_cache_version"] += 1
        st.session_state["ui_active_page"] = "Reports"
        return True

    return False


def main() -> None:
    _ensure_state()
    _inject_host_chrome()

    cfg, fetch, cleaned = get_active_data()
    # The full analytics payload is expensive (optimisation, backtests and
    # econometric fits). Keep it in this user's session and rebuild only when
    # data, analysis parameters, report exports or saved snapshots change.
    reports_cache = st.session_state.get("reports_cache")
    cache_key = (
        cfg.hash_key(),
        fetch.fetched_at.isoformat(),
        repr(st.session_state["module_params"]),
        reports_cache.get("ts") if reports_cache else None,
        st.session_state.get("loaded_snapshot_id"),
        st.session_state.get("payload_cache_version", 0),
    )
    if st.session_state.get("payload_cache_key") != cache_key or st.session_state.get("payload_cache") is None:
        st.session_state["payload_cache"] = build_full_payload(
            cfg=cfg,
            fetch=fetch,
            cleaned=cleaned,
            params=st.session_state["module_params"],
            reports_cache=reports_cache,
            loaded_snapshot_id=st.session_state.get("loaded_snapshot_id"),
            active_page=st.session_state.get("ui_active_page", "Home"),
        )
        st.session_state["payload_cache_key"] = cache_key

    payload = dict(st.session_state["payload_cache"])
    payload["active_page"] = st.session_state.get("ui_active_page", "Home")
    # Logo.dev's publishable key is designed for browser image URLs.
    # Keep the secret key server-side; never pass an sk_ key to the frontend.
    try:
        payload["logo_dev_publishable_key"] = str(
            st.secrets.get("LOGO_DEV_PUBLISHABLE_KEY", "")
        ).strip()
    except Exception:
        payload["logo_dev_publishable_key"] = ""

    event = _banking_terminal(payload=payload, key="terminal_host", default=None)
    if _handle_event(event):
        st.rerun()


if __name__ == "__main__":
    main()
