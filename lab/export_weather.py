"""Export the day-ahead weather fade table for the Trading Lab page (docs/lab/data/weather.json).

One row per delivery hour: N2EX day-ahead price, intraday MID, system price, the wind forecast that was
public before the 09:50 D-1 auction (Open-Meteo ECMWF/GFS/ICON ensemble, as capacity factor), its
trailing-90-day percentile, model disagreement and metered wind. Built by weather-fade/day-ahead/features.py
(branch weather-fade-day-ahead). Run:  python lab/export_weather.py path/to/features.parquet
"""
import json, os, sys
import numpy as np, pandas as pd

src = sys.argv[1] if len(sys.argv) > 1 else "weather_features.parquet"
OUT = os.path.join(os.path.dirname(__file__), "..", "docs", "lab", "data", "weather.json")
df = pd.read_parquet(src).sort_values("hour").reset_index(drop=True)

def col(s, d):
    return [None if not np.isfinite(v) else (int(round(v)) if d == 0 else round(float(v), d)) for v in s.to_numpy(dtype=float)]

out = {
    "t": (df.hour.astype("int64") // 60_000_000).astype(int).tolist() if df.hour.dtype.unit == "us" else (df.hour.astype("int64") // 60_000_000_000).astype(int).tolist(),
    "day": [d.strftime("%Y-%m-%d") for d in df.delivery_day],
    "hour_uk": df.hour_uk.astype(int).tolist(),
    "da": col(df.da, 1), "mid": col(df.mid, 1), "sip": col(df.sip, 1),
    "wind_fc": col(df.wind_fc, 3), "wind_pct": col(df.wind_pct, 3), "disagree": col(df.disagree, 3),
    "disagree_med": col(df.disagree_median, 3), "momentum": col(df.momentum, 3), "temp_fc": col(df.temp_fc, 1),
    "wind_mw": col(df.wind_mw, 0),
    "split": {"train_end": "2025-12-31", "valid_end": "2026-06-30"},
}
json.dump(out, open(OUT, "w"), separators=(",", ":"))
print(len(df), "rows ->", OUT, os.path.getsize(OUT) // 1024, "KB")
