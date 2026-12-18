"""SQLite persistence for saved research snapshots."""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

# Set BANKSCOPE_DB_PATH to a persistent writable volume in hosted deployments.
# Streamlit Community Cloud local storage is ephemeral between rebuilds/restarts.
_default_db = Path(__file__).resolve().parent.parent / "data" / "analytics_history.db"
DB_PATH = Path(os.environ.get("BANKSCOPE_DB_PATH", str(_default_db))).expanduser()


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS saved_analyses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            label TEXT NOT NULL,
            config_json TEXT NOT NULL,
            summary_json TEXT NOT NULL,
            decisions_json TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def save_analysis(label: str, config_dict: dict[str, Any], summary_df: pd.DataFrame, decisions: list[Any]) -> int:
    """Persist an analysis snapshot to SQLite and return the new row ID."""
    created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    dec_payload = [
        {
            "ticker": d.ticker,
            "company_name": d.company_name,
            "overall_score": d.overall_score,
            "risk_score": d.risk_score,
            "classification": d.classification,
            "suggested_weight_pct": d.suggested_weight_pct,
            "suggested_amount": d.suggested_amount,
            "disagreement_flag": d.disagreement_flag,
        }
        for d in decisions
    ]
    with _connect() as conn:
        cur = conn.execute(
            "INSERT INTO saved_analyses (created_at, label, config_json, summary_json, decisions_json) VALUES (?, ?, ?, ?, ?)",
            (
                created_at,
                label.strip() or f"Snapshot {created_at}",
                json.dumps(config_dict, default=str),
                summary_df.to_json(orient="records"),
                json.dumps(dec_payload, default=str),
            ),
        )
        conn.commit()
        return int(cur.lastrowid)


def list_analyses() -> pd.DataFrame:
    """Return metadata table of saved analyses ordered newest first."""
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, created_at, label, config_json, decisions_json FROM saved_analyses ORDER BY id DESC"
        ).fetchall()
    records = []
    for rid, created, label, cfg_s, dec_s in rows:
        cfg = json.loads(cfg_s)
        decs = json.loads(dec_s)
        top_pick = decs[0]["ticker"] if decs else "—"
        records.append({
            "ID": rid,
            "Saved At": created,
            "Label": label,
            "Tickers": ", ".join(cfg.get("tickers", [])),
            "Frequency": cfg.get("frequency", "Daily"),
            "Horizon": f"{cfg.get('horizon_years', 5)}Y",
            "Appetite": cfg.get("risk_appetite", "Moderate"),
            "Top Scored": top_pick,
        })
    return pd.DataFrame(records)


def load_analysis(record_id: int) -> dict[str, Any] | None:
    """Load a specific saved analysis snapshot by ID."""
    with _connect() as conn:
        row = conn.execute(
            "SELECT id, created_at, label, config_json, summary_json, decisions_json FROM saved_analyses WHERE id = ?",
            (record_id,),
        ).fetchone()
    if not row:
        return None
    return {
        "id": row[0],
        "created_at": row[1],
        "label": row[2],
        "config": json.loads(row[3]),
        "summary_df": pd.DataFrame(json.loads(row[4])) if row[4] else pd.DataFrame(),
        "decisions": json.loads(row[5]),
    }


def delete_analysis(record_id: int) -> None:
    """Delete a saved analysis snapshot."""
    with _connect() as conn:
        conn.execute("DELETE FROM saved_analyses WHERE id = ?", (record_id,))
        conn.commit()
