"""Export the imbalance feature table for the Trading Lab page (docs/lab/data/imbalance.json).

Columnar JSON, one entry per half-hour from Jan 2024. The browser re-fits the logistic regression
(the swarm's surviving `linear_niv` variant) and re-runs the walk-forward backtest from this.
Run after `python imbalance/data.py && python imbalance/features.py`:  python lab/export_imbalance.py
"""
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "imbalance"))
import features  # noqa: E402
from config import TEST_END  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "docs", "lab", "data", "imbalance.json")
FEATS = {  # name: (decimals, plain-English label)
    "niv_last": (0, "Last known NIV (MW)"),
    "niv_prev": (0, "NIV one period earlier (MW)"),
    "niv_mean_2h": (0, "NIV, 2 h average (MW)"),
    "niv_mean_24h": (0, "NIV, 24 h average (MW)"),
    "ngc_imbal": (0, "NESO indicated imbalance (MW)"),
    "spread_last": (1, "Last known SIP − MID (£/MWh)"),
    "spread_mean_2h": (1, "SIP − MID, 2 h average"),
    "spread_mean_24h": (1, "SIP − MID, 24 h average"),
    "wind_err_mean_2h": (0, "Wind forecast error, 2 h avg (MW)"),
    "demand_err_mean_2h": (0, "Demand forecast error, 2 h avg (MW)"),
    "wind_rev": (0, "Wind forecast revision since day-ahead (MW)"),
    "shape_median_28d": (1, "Same half-hour, 28-day median spread"),
}
df = features.load()
df = df[df.start < TEST_END + pd.Timedelta(days=40)].reset_index(drop=True)

def col(s, d):
    return [None if not np.isfinite(v) else (int(round(v)) if d == 0 else round(float(v), d)) for v in s.to_numpy(dtype=float)]

out = {
    "t0": int(df.start.iloc[0].timestamp() // 60),          # minutes since epoch of row 0; rows are every 30 min
    "n": len(df),
    "missing": [i for i, ok in enumerate((df.start - df.start.iloc[0]) == pd.to_timedelta(np.arange(len(df)) * 30, "min")) if not ok][:5],
    "split": {"train_end": "2025-07-01", "valid_end": "2026-01-01", "test_end": "2026-12-01"},
    "sp": df.sp.astype(int).tolist(),
    "spread": col(df.spread, 1), "sip": col(df.sip, 1), "mid": col(df.mid, 1), "niv": col(df.niv, 0),
    "features": {k: col(df[k], d) for k, (d, _) in FEATS.items()},
    "labels": {k: lab for k, (_, lab) in FEATS.items()},
    "default": ["niv_last", "niv_mean_2h", "ngc_imbal", "spread_mean_2h", "wind_err_mean_2h", "demand_err_mean_2h"],
}
assert not out["missing"], "time grid has gaps"
json.dump(out, open(OUT, "w"), separators=(",", ":"))
print(len(df), "rows ->", OUT, os.path.getsize(OUT) // 1024, "KB")
