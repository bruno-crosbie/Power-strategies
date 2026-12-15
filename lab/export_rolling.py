"""Export the rolling ML dataset for the lab page (docs/lab/data/rolling.json).

Rows are every half-hour from 1 Jul 2021 (UTC), 48 per day, so row i belongs to day i // 48.
Each feature and the spread are stored as base64 int16 with a per-series scale (NaN = -32768).
Run after rolling/build_dataset.py.
"""
import base64
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "rolling"))
from build_dataset import FEATURES  # noqa: E402
from engine import SEL_END, SEL_START, Cfg, Data, run, summary  # noqa: E402

df = pd.read_parquet(ROOT / "rolling/data/dataset.parquet")
assert len(df) % 48 == 0 and (df.start.diff().dropna() == pd.Timedelta(minutes=30)).all()


def pack(x, scale):
    q = np.where(np.isfinite(x), np.clip(np.round(np.nan_to_num(x) / scale), -32767, 32767), -32768).astype("<i2")
    return base64.b64encode(q.tobytes()).decode()


feats = []
for fid, label, unit in FEATURES:
    x = df[fid].to_numpy(float)
    scale = float(np.nanmax(np.abs(x))) / 32000
    feats.append({"id": fid, "label": label, "unit": unit, "scale": scale, "data": pack(x, scale)})

day = df.start.dt.floor("D")
daily = df.assign(day=day).groupby("day").agg(mid=("mid", "mean"), abs_spread=("spread", lambda s: s.abs().mean()), niv=("niv", "mean"))
d0 = day.iloc[0]
D = Data(df)
ref = {}
for w in (30, 365):
    pnl, _, _ = run(D, Cfg(window=w))
    se = int((SEL_END - d0) / pd.Timedelta(days=1))
    ref[str(w)] = {"sel": summary(pnl, D.first, se), "hold": summary(pnl, se, D.D)}
out = {
    "day0": int(d0.timestamp() * 1000), "days": int(len(df) // 48), "rows": int(len(df)),
    "first": int((SEL_START - d0) / pd.Timedelta(days=1)), "sel_end": int((SEL_END - d0) / pd.Timedelta(days=1)),
    "feats": feats, "spread": {"scale": 0.25, "data": pack(df.spread.to_numpy(float), 0.25)},
    "daily": {k: [None if not np.isfinite(v) else round(float(v), 1) for v in daily[k]] for k in daily.columns},
    "ref": {k: {p: {m: float(v) for m, v in s.items()} for p, s in r.items()} for k, r in ref.items()},
}
p = ROOT / "docs/lab/data/rolling.json"
p.write_text(json.dumps(out, separators=(",", ":")))
print(p, round(p.stat().st_size / 1e6, 2), "MB", out["ref"])
