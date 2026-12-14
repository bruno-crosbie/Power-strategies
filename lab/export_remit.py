"""Export REMIT outage events for the Trading Lab page (docs/lab/data/remit.json).

One row per unplanned outage of >= 200 MW (publish lag <= 1 day, not demand-side), with everything
the browser needs to re-run variant E's rule for any slider setting:
  * path: MID minus the frozen baseline (GBP/MWh) for each of the 24 half-hours after entry
          (entry = first half-hour starting >= 15 min after publication; null after the outage ends)
  * margin_min / nd_max: tightest day-ahead margin and highest net demand forecast over the first H hours,
          for H in HORIZONS (day-ahead forecasts only, as in variant E)
Run: REMIT_DATA=/path/to/remit/data python lab/export_remit.py
"""
import json, os, numpy as np, pandas as pd
D = os.environ.get("REMIT_DATA", "/mnt/project-files/remit/data") + "/"
OUT = os.path.join(os.path.dirname(__file__), "..", "docs", "lab", "data", "remit.json")
HORIZONS = [1, 2, 3, 4, 6, 8, 12]
N = 24

hh = pd.read_parquet(D + "hh_features.parquet", columns=["t", "mid", "baseline", "margin_fc", "net_demand_fc", "sp", "dow"]).set_index("t").sort_index()
grid = pd.date_range(hh.index.min(), hh.index.max(), freq="30min")
hh = hh.reindex(grid)
edge = (hh.mid - hh.baseline).to_numpy()
mg = hh.margin_fc.to_numpy(); nd = hh.net_demand_fc.to_numpy()
local = grid.tz_convert("Europe/London")
sp = (local.hour * 2 + local.minute // 30).to_numpy(); dow = local.dayofweek.to_numpy()

ev = pd.read_parquet(D + "events.parquet")
ev = ev[(ev.lost_mw >= 200) & (ev.publish_lag_min.abs() <= 1440) & (ev.eventType != "Consumption unavailability") & ev.publishTime.notna()]
ev = ev[(ev.publishTime >= "2021-01-01") & (ev.publishTime < grid[-1])].sort_values("publishTime")
entry = (ev.publishTime + pd.Timedelta("15min")).dt.ceil("30min")
end = ev.eventEndTime.fillna(entry + pd.Timedelta("12h"))
i0 = grid.searchsorted(entry.to_numpy())
navail = np.clip(np.ceil((end - entry).dt.total_seconds().to_numpy() / 1800), 0, N).astype(int)

fuels = sorted(ev.fuelType.fillna("Unknown").unique()); fidx = {f: i for i, f in enumerate(fuels)}
rows = []
for k, r in enumerate(ev.itertuples()):
    a, n = i0[k], navail[k]
    if n <= 0 or a + 1 >= len(grid):
        continue
    path = [None if (j >= n or a + j >= len(grid) or not np.isfinite(edge[a + j])) else round(float(edge[a + j]), 1) for j in range(N)]
    if all(p is None for p in path):
        continue
    mm, nm = [], []
    for H in HORIZONS:
        b = min(a + min(2 * H, n), len(grid))
        m_ = mg[a:b]; d_ = nd[a:b]
        mm.append(int(round(np.nanmin(m_))) if np.isfinite(m_).any() else None)
        nm.append(int(round(np.nanmax(d_))) if np.isfinite(d_).any() else None)
    rows.append([int(entry.iloc[k].timestamp() // 60), r.assetId, fidx[r.fuelType if isinstance(r.fuelType, str) else "Unknown"],
                 int(r.lost_mw), int(round(r.publish_lag_min)), int(sp[a]), int(dow[a]), int(n), path, mm, nm, r.participantId])
out = {"fields": ["entry_min", "asset", "fuel", "lost_mw", "lag_min", "sp", "dow", "n_avail", "path", "margin_min", "nd_max", "participant"],
       "horizons": HORIZONS, "fuels": fuels,
       "periods": {"train": ["2021-01-01", "2024-01-01"], "val": ["2024-01-01", "2025-01-01"], "test": ["2025-01-01", "2026-12-01"], "live": ["2026-12-01", "2030-01-01"]},
       "events": rows}
os.makedirs(os.path.dirname(OUT), exist_ok=True)
json.dump(out, open(OUT, "w"), separators=(",", ":"))
print(len(rows), "events ->", OUT, os.path.getsize(OUT) // 1024, "KB")
