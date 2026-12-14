"""Variant F: big single-unit trips.
Buy power (paper) only after an unambiguous, fresh, unplanned trip of one large unit:
  production unavailability, not an interconnector, lost_mw >= LOST_MIN and lost_mw/normalCapacity >= FRAC_MIN,
  published within 60 min of the event start (-60 <= publish_lag_min <= 60: no stale news),
  cause text not planned/maintenance/commissioning/test/ambient, and no other message for the same unit in the prior 24 h.
A few interpretable knobs (system margin filter, horizon rule incl. "hold through the next evening peak",
whether to stop at the stated event end, tiered size by tightness) are fit on 2021-22 and picked on 2023.
Val (2024) is scored once at the end. Features: REMIT fields at publish + day-ahead margin_fc only (no prices)."""
import sys, os, json, itertools, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, __import__("os").environ.get("REMIT_HOME", "/home/user/remit") + "/harness")
from evaluate import score

D = __import__("os").environ.get("REMIT_DATA", __import__("os").environ.get("REMIT_DATA", "/mnt/project-files/remit/data")) + "/"
PARAMS_FILE = os.path.join(HERE, "chosen_params.json")
FRAC_MIN, LAG_MIN, LAG_MAX, FRESH_H = 0.8, -60.0, 60.0, 24.0
PLANNED_RE = "plan|maint|commission|test|ambient|compliance|return from outage"
PEAK_END_LOCAL = 19.5  # 19:30 local = end of evening peak (SP 38)

_hh = None; _hist = None
def _margin():
    global _hh
    if _hh is None:
        _hh = pd.read_parquet(D + "hh_features.parquet", columns=["t", "margin_fc", "net_demand_fc"]).set_index("t").sort_index()
    return _hh

def _history():
    global _hist
    if _hist is None:
        _hist = pd.read_parquet(D + "events.parquet", columns=["mrid", "publishTime", "affectedUnit"])
    return _hist

def features(events_df):
    e = events_df.copy()
    e["frac"] = e.lost_mw / e.normalCapacity
    unit = e.affectedUnit.fillna("").astype(str); asset = e.assetId.fillna("").astype(str)
    e["is_ic"] = unit.str.startswith("I_") | asset.str.startswith("I_")
    e["planned"] = e.cause.fillna("").str.contains(PLANNED_RE, case=False)
    # freshness: hours since the previous message on the same unit (only messages published strictly earlier)
    hist = pd.concat([_history(), e[["mrid", "publishTime", "affectedUnit"]]]).drop_duplicates("mrid")
    hist = hist.sort_values("publishTime")
    hist["prev_gap_h"] = hist.groupby("affectedUnit").publishTime.diff().dt.total_seconds() / 3600
    e = e.merge(hist[["mrid", "prev_gap_h"]], on="mrid", how="left")
    e["fresh"] = e.prev_gap_h.isna() | (e.prev_gap_h > FRESH_H)
    entry = (e.publishTime + pd.Timedelta("15min")).dt.ceil("30min")
    e["entry"] = entry
    loc = entry.dt.tz_convert("Europe/London")
    hr = loc.dt.hour + loc.dt.minute / 60
    e["h_to_peak_end"] = np.where(hr < PEAK_END_LOCAL, PEAK_END_LOCAL - hr, 24 + PEAK_END_LOCAL - hr)
    # day-ahead margin over the next 12 h (known before delivery): min of the daily surplus forecast
    m = _margin().margin_fc
    idx = m.index.values
    i0 = idx.searchsorted(entry.dt.tz_convert("UTC").values.astype(idx.dtype)); i1 = idx.searchsorted((entry + pd.Timedelta("12h")).values.astype(idx.dtype))
    mv = m.values; e["margin_min"] = [np.nanmin(mv[a:b]) if b > a and np.isfinite(mv[a:b]).any() else np.nan for a, b in zip(i0, i1)]
    lag = e.publish_lag_min
    e["base_ok"] = ((e.eventType == "Production unavailability") & ~e.is_ic & (e.frac >= FRAC_MIN)
                    & lag.between(LAG_MIN, LAG_MAX) & ~e.planned & e.fresh)
    return e

def horizon(f, rule):
    if rule == "peak":   # hold through the end of the next evening peak, max 12 h, min 1 h
        return np.clip(f.h_to_peak_end.values, 1.0, 12.0)
    return np.full(len(f), float(rule))

def make_trades(events_df, params=None):
    p = params if params is not None else json.load(open(PARAMS_FILE))
    f = features(events_df)
    tight = f.margin_min < p["margin_tight"]
    m = f.base_ok & (f.lost_mw >= p["lost_min"])
    if p["margin_filter"] is not None:
        m &= f.margin_min < p["margin_filter"]
    f = f[m].copy(); tight = tight[m]
    size = np.where(tight, 50.0, 50.0 if p["sizing"] == "flat" else 20.0)
    out = pd.DataFrame({"mrid": f.mrid.values, "size_mw": size, "horizon_h": horizon(f, p["horizon"]),
                        "signal_time": f.publishTime.values})
    out["end_time"] = f.eventEndTime.values if p["stop_at_event_end"] else pd.NaT
    out["signal_time"] = pd.to_datetime(out.signal_time, utc=True); out["end_time"] = pd.to_datetime(out.end_time, utc=True)
    return out

def complexity(p):
    return (p["lost_min"] != 600) + (p["margin_filter"] is not None) + (p["sizing"] != "flat") + (p["horizon"] == "peak") + (not p["stop_at_event_end"])

if __name__ == "__main__":
    ev = pd.read_parquet(D + "events.parquet")
    tr = ev[(ev.publishTime >= "2021-01-01") & (ev.publishTime < "2024-01-01")]
    fit, tune = tr[tr.publishTime < "2023-01-01"], tr[tr.publishTime >= "2023-01-01"]
    rows = []
    grid = itertools.product([600, 700], [None, 3000, 5000], ["flat", "tiered"], [2, 4, 6, 12, "peak"], [True, False])
    for lost_min, mf, sz, hz, stop in grid:
        if sz == "tiered" and mf == 3000: continue          # tiering is moot when everything is already tight
        p = {"lost_min": lost_min, "margin_filter": mf, "margin_tight": 3000, "sizing": sz, "horizon": hz, "stop_at_event_end": stop}
        r = {}
        for nm, d in [("2122", fit), ("23", tune)]:
            t = make_trades(d, p)
            for s in (0, 3):
                x = score(t, "train", slippage=s)
                r[f"pnl{s}_{nm}"] = x["pnl_gbp"]; r[f"n_{nm}"] = x["trades"]; r[f"sh{s}_{nm}"] = x.get("sharpe_ann", 0)
        rows.append({**p, "horizon": str(hz), "cx": complexity(p), **r})
    g = pd.DataFrame(rows); g.to_csv(os.path.join(HERE, "grid.csv"), index=False)
    print(len(g), "combos; top by 2023 pnl (slip 3):")
    print(g.sort_values("pnl3_23", ascending=False).head(15).to_string())
    ok = g[(g.pnl3_2122 > 0) & (g.pnl3_23 > 0)]
    best = ok.pnl3_23.max()
    near = ok[ok.pnl3_23 >= 0.9 * best].sort_values(["cx", "pnl3_23"], ascending=[True, False])
    c = near.iloc[0]
    hz = c.horizon if c.horizon == "peak" else float(c.horizon)
    params = {"lost_min": int(c.lost_min), "margin_filter": None if pd.isna(c.margin_filter) else float(c.margin_filter),
              "margin_tight": 3000.0, "sizing": c.sizing, "horizon": hz, "stop_at_event_end": bool(c.stop_at_event_end)}
    json.dump(params, open(PARAMS_FILE, "w"), indent=1)
    print("chosen:", params, "\n", c.to_dict())

    if os.environ.get("GRID_ONLY"): sys.exit(0)
    va = ev[(ev.publishTime >= "2024-01-01") & (ev.publishTime < "2025-01-01")]
    t_tr = make_trades(tr); t_va = make_trades(va)
    t_tr.to_parquet(os.path.join(HERE, "trades_train.parquet")); t_va.to_parquet(os.path.join(HERE, "trades_val.parquet"))
    out = {"params": params, "train_s0": score(t_tr, "train"), "train_s3": score(t_tr, "train", slippage=3.0),
           "val_s0": score(t_va, "val"), "val_s3": score(t_va, "val", slippage=3.0)}
    for k, v in out.items(): print(k, v)
    json.dump(out, open(os.path.join(HERE, "results.json"), "w"), indent=1)
