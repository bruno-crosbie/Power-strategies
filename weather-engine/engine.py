"""The two calls another model needs.

    from engine import history, latest
    past = history("noon")      # or "auction" or "2h": forecasts as they would have been made, one row per hour (UTC)
    now = latest()              # the live forecast, indexed by target and hour

op = operator forecast, p = engine forecast, miss = expected absolute error in MW, conf = 0 to 100, q10 to q90 = range,
op_high = chance that the operator's number is too high, op_big = chance that it is wrong by more than the size in `big`.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
URL = "https://bruno-crosbie.github.io/Power-strategies/weather/data/latest.json"


def history(issue="noon", version=2) -> pd.DataFrame:
    """Version 2 uses more weather data. Its settings were fixed on 2022 to 2024, but 2025 and 2026 had been scored once before with version 1."""
    return pd.read_parquet(HERE / "results" / f"history{'2' if version == 2 else ''}_{issue}.parquet")


def latest(source=None) -> pd.DataFrame:
    """Reads the checked-out file, or the published one when `source` is URL."""
    source = source or HERE.parent / "docs" / "weather" / "data" / "latest.json"
    if str(source).startswith("http"):
        import requests
        d = requests.get(source, timeout=30).json()
    else:
        d = json.loads(Path(source).read_text())
    parts = {n: pd.DataFrame({k: v for k, v in x.items() if k != "big"}).assign(big=x["big"]) for n, x in d["targets"].items()}
    out = pd.concat(parts, names=["target"]).reset_index(level=0)
    out["t"] = pd.to_datetime(out.t, utc=True)
    out = out.set_index(["target", "t"]).sort_index()
    out.attrs["made"] = d["made"]
    return out
