"""Central configuration and domain constants for Banking & Investment Analytics."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from typing import Literal

FrequencyType = Literal["Daily", "Weekly", "Monthly"]
HorizonType = Literal[1, 5]
RiskAppetiteType = Literal["Conservative", "Moderate", "Aggressive"]

FREQUENCY_MAP: dict[FrequencyType, dict[str, str | int]] = {
    "Daily": {"interval": "1d", "periods_per_year": 252, "min_obs": 60, "label": "Trading days"},
    "Weekly": {"interval": "1wk", "periods_per_year": 52, "min_obs": 24, "label": "Weeks"},
    "Monthly": {"interval": "1mo", "periods_per_year": 12, "min_obs": 12, "label": "Months"},
}

PRESET_INDIAN_BANKS: dict[str, str] = {
    "KOTAKBANK.NS": "Kotak Mahindra Bank",
    "ICICIBANK.NS": "ICICI Bank",
    "HDFCBANK.NS": "HDFC Bank",
    "AXISBANK.NS": "Axis Bank",
    "SBIN.NS": "State Bank of India",
    "INDUSINDBK.NS": "IndusInd Bank",
    "BANDHANBNK.NS": "Bandhan Bank",
    "BANKBARODA.NS": "Bank of Baroda",
    "PNB.NS": "Punjab National Bank",
    "IDFCFIRSTB.NS": "IDFC First Bank",
}

DEFAULT_TICKERS: list[str] = [
    "KOTAKBANK.NS",
    "ICICIBANK.NS",
    "HDFCBANK.NS",
    "AXISBANK.NS",
]

BENCHMARK_PRESETS: dict[str, str] = {
    "^NSEBANK": "NIFTY Bank Index",
    "^NSEI": "NIFTY 50 Index",
    "^BSESN": "BSE SENSEX",
    "^GSPC": "S&P 500 Index",
    "BKX": "KBW Nasdaq Bank Index",
}

DEFAULT_BENCHMARK: str = "^NSEBANK"

APPETITE_PROFILE: dict[RiskAppetiteType, dict[str, float | str]] = {
    "Conservative": {
        "max_single_weight": 0.35,
        "target_vol_cap": 0.18,
        "preferred_portfolio": "Minimum Variance",
        "risk_score_cap": 45.0,
        "description": "Prioritises capital preservation, low drawdown, and minimal conditional volatility.",
    },
    "Moderate": {
        "max_single_weight": 0.45,
        "target_vol_cap": 0.24,
        "preferred_portfolio": "Maximum Sharpe Ratio",
        "risk_score_cap": 65.0,
        "description": "Balances return per unit of risk with diversification and controlled downside exposure.",
    },
    "Aggressive": {
        "max_single_weight": 0.65,
        "target_vol_cap": 0.35,
        "preferred_portfolio": "Max Return (Vol-Constrained)",
        "risk_score_cap": 82.0,
        "description": "Targets higher compound return and trend capture while accepting wider volatility.",
    },
}


def default_start_date(end: date | None = None, years: int = 5) -> date:
    """Return a date `years` before `end`, handling leap years safely."""
    end_d = end or date.today()
    try:
        return end_d.replace(year=end_d.year - years)
    except ValueError:
        return end_d - timedelta(days=365 * years)


@dataclass
class AnalysisConfig:
    """Central analytical configuration shared across all platform modules."""

    tickers: list[str] = field(default_factory=lambda: list(DEFAULT_TICKERS))
    start_date: date = field(default_factory=lambda: default_start_date(years=5))
    end_date: date = field(default_factory=date.today)
    frequency: FrequencyType = "Daily"
    benchmark_ticker: str = DEFAULT_BENCHMARK
    horizon_years: HorizonType = 5
    risk_appetite: RiskAppetiteType = "Moderate"
    investment_amount: float = 1_000_000.0
    risk_free_rate: float = 0.065

    @property
    def interval(self) -> str:
        return str(FREQUENCY_MAP[self.frequency]["interval"])

    @property
    def periods_per_year(self) -> int:
        return int(FREQUENCY_MAP[self.frequency]["periods_per_year"])

    @property
    def min_observations(self) -> int:
        return int(FREQUENCY_MAP[self.frequency]["min_obs"])

    def to_dict(self) -> dict:
        data = asdict(self)
        data["start_date"] = self.start_date.isoformat()
        data["end_date"] = self.end_date.isoformat()
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "AnalysisConfig":
        payload = dict(data)
        if isinstance(payload.get("start_date"), str):
            payload["start_date"] = date.fromisoformat(payload["start_date"])
        if isinstance(payload.get("end_date"), str):
            payload["end_date"] = date.fromisoformat(payload["end_date"])
        return cls(**payload)

    def hash_key(self) -> str:
        serialized = json.dumps(self.to_dict(), sort_keys=True)
        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()[:16]
