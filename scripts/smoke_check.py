"""Fast source/import smoke check for deployment packaging."""
from __future__ import annotations
import importlib

MODULES = [
    "config.settings", "core.data_acquisition", "core.data_cleaning",
    "core.econometrics", "core.portfolio_optimization",
    "core.trading_strategies", "core.decision_engine", "core.storage",
    "core.payload_builder",
]

def main() -> None:
    for name in MODULES:
        importlib.import_module(name)
        print(f"OK {name}")
    print("BANKSCOPE source import smoke check passed.")

if __name__ == "__main__":
    main()
