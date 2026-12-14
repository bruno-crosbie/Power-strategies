"""Variant C - lookup table (no ML).
Bucket each REMIT unplanned-outage event by fuel group x lost_mw band x margin_fc band x time-of-day band.
Per bucket: mean and (day-clustered) standard error of the harness event target from training events.
Trade (long) only buckets with >= min_count events whose mean - k*SE beats the cost hurdle.
Tuning: fit tables on 2021-22, pick params on 2023 (inner validation). Final table refit on 2021-23.
"""
import sys, json, itertools, pickle, os, time
sys.path.insert(0, __import__("os").environ.get("REMIT_HOME", "/home/user/remit") + "/harness")
import numpy as np, pandas as pd
from evaluate import score, event_targets

D = __import__("os").environ.get("REMIT_DATA", __import__("os").environ.get("REMIT_DATA", "/mnt/project-files/remit/data")) + "/"
HERE = os.path.dirname(os.path.abspath(__file__))
COST = 2.0

FUEL_MAP = {"Fossil Gas": "gas", "Biomass": "biomass", "Fossil Hard coal": "coal_oil", "Fossil Brown coal/Lignite": "coal_oil",
            "Fossil Oil": "coal_oil", "Nuclear": "nuclear", "Wind Offshore": "wind", "Wind Onshore": "wind",
            "Hydro Pumped Storage": "hydro", "Hydro Water Reservoir": "hydro", "Other": "other"}

_hh = None
def _hh_feats():
    global _hh
    if _hh is None:
        _hh = pd.read_parquet(D + "hh_features.parquet", columns=["t", "margin_fc", "p_avg30"]).set_index("t").sort_index()
    return _hh

def tod_band(hour):
    # night 23:00-07:00, evening peak 16:00-20:00, day otherwise (UK local time of entry)
    return np.where((hour >= 23) | (hour < 7), "night", np.where((hour >= 16) & (hour < 20), "peak", "day"))

def base_features(ev):
    """Only publish-time REMIT fields + day-ahead margin_fc at the entry half-hour."""
    f = pd.DataFrame(index=ev.index)
    f["fuel"] = ev.fuelType.map(FUEL_MAP).fillna("other")
    f["lost_mw"] = ev.lost_mw.fillna(0)
    entry = (ev.publishTime + pd.Timedelta("15min")).dt.ceil("30min")
    f["entry"] = entry
    hh = _hh_feats()
    f["margin_fc"] = hh.margin_fc.reindex(pd.DatetimeIndex(entry)).values
    f["p_avg30"] = hh.p_avg30.reindex(pd.DatetimeIndex(entry)).values   # price level known at D-1 (prices to D-2)
    f["tod"] = tod_band(entry.dt.tz_convert("Europe/London").dt.hour.values)
    f["date"] = entry.dt.tz_convert("Europe/London").dt.date
    lag = ev.publish_lag_min
    f["ok"] = lag.abs().le(1440) & ev.publishTime.notna()
    # outage must be (about to be) live when we enter, and not already over
    f["ok"] &= (ev.eventStartTime <= entry + pd.Timedelta("2h")) & (ev.eventEndTime.isna() | (ev.eventEndTime > entry))
    return f

def bucketize(f, p):
    lb = pd.Series(np.digitize(f.lost_mw, p["lost_edges"]), index=f.index).astype(str)
    mb = pd.Series(np.digitize(f.margin_fc.fillna(p["margin_edges"][0] + 1e-9 if len(p["margin_edges"]) else 0), p["margin_edges"]), index=f.index).astype(str)
    parts = {"F": f.fuel, "L": "L" + lb, "M": "M" + mb, "T": f.tod.astype(str)}
    out = pd.Series("", index=f.index)
    for c in p["dims"]:
        out = out + parts[c] + "|"
    return out.str.rstrip("|")

def _scale(f, p):
    """GBP edges scale with price level: optionally express target relative to p_avg30 (known in advance)."""
    if p["normalise"]:
        return f.p_avg30.fillna(f.p_avg30.median()).clip(lower=20) / 100.0
    return pd.Series(1.0, index=f.index)

def fit_table(f, y, p):
    y = y.reindex(f.index); d = f[f.ok & (f.lost_mw >= p["lost_min"]) & y.notna()].copy()
    d["y"] = y.reindex(d.index) / _scale(d, p); d["b"] = bucketize(d, p)
    # cluster by (bucket, day): events on the same day share prices, so count days not events
    g = d.groupby(["b", "date"]).y.agg(["mean", "size"]).reset_index()
    t = g.groupby("b").agg(mean_day=("mean", "mean"), sd=("mean", "std"), n_days=("mean", "size"), n_events=("size", "sum"))
    t["mean_ev"] = d.groupby("b").y.mean()
    t["se"] = t.sd / np.sqrt(t.n_days)
    return t

def select_events(f, p, tab):
    """Return mrids of events whose bucket passes: n_days >= min_count and scale*(mean - k*se) > cost + hurdle."""
    d = f[f.ok & (f.lost_mw >= p["lost_min"])]
    b = bucketize(d, p)
    t = tab[tab.n_days >= p["min_count"]]
    lcb_unit = (t.mean_ev - p["k"] * t.se).reindex(b.values).values
    edge = lcb_unit * _scale(d, p).values
    keep = np.nan_to_num(edge, nan=-1e9) > COST + p["hurdle_extra"]
    return d.index[keep], b[keep]

def trades_from(f, p, tab):
    sel, _ = select_events(f, p, tab)
    return pd.DataFrame({"mrid": sel, "size_mw": p["size_mw"], "horizon_h": p["horizon_h"]})

def edges_for(f_train, p):
    d = f_train[f_train.ok & (f_train.lost_mw >= p["lost_min"])]
    me = list(np.nanquantile(d.margin_fc, [1/3, 2/3]))
    if p["lost_scheme"] == "terciles":
        le = list(np.quantile(d.lost_mw, [1/3, 2/3]))
    elif p["lost_scheme"] == "fixed":
        le = [100.0, 300.0]
    else:  # two bands
        le = [float(np.median(d.lost_mw))]
    return le, me


# ---- fast replica of harness score() P&L for inner tuning only (validated against score below) ----
_fh = None
def fast_pnl(trades, ev, slippage=0.0, cost=2.0, max_open=50.0, daily_loss=10_000.0):
    global _fh
    if _fh is None:
        h = pd.read_parquet(D + "hh_features.parquet", columns=["t", "mid", "baseline"]).dropna().set_index("t").sort_index()
        _fh = (h.index, (h.mid - h.baseline).values)
    idx, edge = _fh
    t = trades.join(ev[["publishTime", "eventEndTime"]], on="mrid", how="inner").sort_values("publishTime", kind="stable")
    if len(t) == 0: return 0.0, 0
    entry = (t.publishTime + pd.Timedelta("15min")).dt.ceil("30min")
    end = np.minimum(entry + pd.to_timedelta(np.clip(t.horizon_h.values, 0.5, 12), unit="h"), t.eventEndTime.fillna(entry + pd.Timedelta("12h")))
    i0 = idx.searchsorted(pd.DatetimeIndex(entry)); i1 = idx.searchsorted(pd.DatetimeIndex(end))
    days = entry.dt.tz_convert("Europe/London").dt.date.values
    open_mw = np.zeros(len(idx)); day = {}; tot = 0.0; n = 0
    for a, b, d, s in zip(i0, i1, days, t.size_mw.values):
        if b <= a: continue
        if day.get(d, 0) <= -daily_loss: continue
        room = max_open - open_mw[a:b].max()
        size = np.sign(s) * min(abs(s), max(room, 0))
        if size == 0: continue
        open_mw[a:b] += abs(size)
        pnl = (np.mean(np.sign(size) * edge[a:b]) - cost - slippage) * abs(size) * 0.5 * (b - a)
        day[d] = day.get(d, 0) + pnl; tot += pnl; n += 1
    return tot, n

# ---------------- persisted model for make_trades ----------------
def make_trades(events_df, model_path=os.path.join(HERE, "model.pkl")):
    """events_df: events.parquet-style frame (mrid column or index). Returns trades df (mrid, size_mw, horizon_h)."""
    with open(model_path, "rb") as fh:
        m = pickle.load(fh)
    ev = events_df.set_index("mrid") if "mrid" in events_df.columns else events_df
    f = base_features(ev)
    return trades_from(f, m["params"], m["table"])

def main():
    t0 = time.time()
    ev = pd.read_parquet(D + "events.parquet").set_index("mrid")
    ev = ev[(ev.publishTime >= "2021-01-01") & (ev.publishTime < "2025-01-01")]   # never touch 2025+
    f = base_features(ev)
    is_fit = (ev.publishTime < "2023-01-01")
    is_tune = (ev.publishTime >= "2023-01-01") & (ev.publishTime < "2024-01-01")
    is_train = ev.publishTime < "2024-01-01"
    is_val = ev.publishTime >= "2024-01-01"
    targets = {}
    for h in [3, 6, 12]:
        y = event_targets(horizon_h=h).target_gbp_mwh.reindex(ev.index)
        y[~is_train] = np.nan                    # never use 2024+ outcomes in fitting
        targets[h] = y

    DIMS = ["FLMT", "FMT", "LMT", "FLM", "FLT", "FM", "MT", "FL"]
    grid = dict(horizon_h=[3, 6, 12], lost_min=[1, 50], lost_scheme=["terciles", "fixed"], dims=DIMS, normalise=[False, True],
                min_count=[15, 30, 60], k=[0.5, 1.0, 1.5, 2.0], hurdle_extra=[0.0, 1.5, 3.0])
    rows, cache = [], {}
    for h, lm, ls, dm, nz in itertools.product(grid["horizon_h"], grid["lost_min"], grid["lost_scheme"], grid["dims"], grid["normalise"]):
        if "L" not in dm and ls != "terciles": continue
        p0 = dict(horizon_h=h, lost_min=lm, lost_scheme=ls, dims=dm, normalise=nz, size_mw=50)
        p0["lost_edges"], p0["margin_edges"] = edges_for(f[is_fit], p0)
        tab = fit_table(f[is_fit], targets[h], p0)
        for mc, k, he in itertools.product(grid["min_count"], grid["k"], grid["hurdle_extra"]):
            p = dict(p0, min_count=mc, k=k, hurdle_extra=he)
            tr = trades_from(f[is_tune], p, tab)
            key = (h, tuple(sorted(tr.mrid)))
            if key not in cache:
                p0_, n_ = fast_pnl(tr, ev, 0.0); p3_, _ = fast_pnl(tr, ev, 3.0)
                cache[key] = (n_, round(p0_), round(p3_))
            n_, a0, a3 = cache[key]
            rows.append(dict(horizon_h=h, lost_min=lm, lost_scheme=ls, dims=dm, normalise=nz, min_count=mc, k=k, hurdle_extra=he,
                             trades=n_, pnl0=a0, pnl3=a3))
    G = pd.DataFrame(rows)
    G["obj"] = (G.pnl0 + G.pnl3) / 2
    G.to_csv(os.path.join(HERE, "tuning_2023.csv"), index=False)
    print(f"{len(G)} configs tried, {len(cache)} distinct trade sets, {time.time()-t0:.0f}s")
    # selection: objective = mean(2023 P&L at slippage 0, at slippage 3), smoothed over neighbouring (k, hurdle_extra)
    # grid points to avoid knife-edge picks; require >= 40 executed trades; ties -> larger min_count.
    grp = ["horizon_h", "lost_min", "lost_scheme", "dims", "normalise", "min_count"]
    ki = G.k.map({v: i for i, v in enumerate(grid["k"])}); hi = G.hurdle_extra.map({v: i for i, v in enumerate(grid["hurdle_extra"])})
    o = pd.Series(G.obj.values, index=pd.MultiIndex.from_arrays([G[c] for c in grp] + [ki, hi]))
    G["obj_s"] = [np.mean([o[b + (a + da, c + dc)] for da in (-1, 0, 1) for dc in (-1, 0, 1) if (b + (a + da, c + dc)) in o.index])
                  for b, a, c in zip(G[grp].itertuples(index=False, name=None), ki, hi)]
    G.to_csv(os.path.join(HERE, "tuning_2023.csv"), index=False)
    G2 = G[G.trades >= 40].sort_values(["obj_s", "min_count"], ascending=False)
    print("Top 15 configs on 2023 inner validation (fit 2021-22):\n", G2.head(15).to_string(index=False))
    print("Best smoothed objective by bucket dimensions:\n", G2.groupby("dims").obj_s.max().sort_values().round(0).to_string())
    best = G2.iloc[0]
    p = dict(horizon_h=int(best.horizon_h), lost_min=float(best.lost_min), lost_scheme=best.lost_scheme, dims=best.dims,
             normalise=bool(best.normalise), size_mw=50, min_count=int(best.min_count), k=float(best.k), hurdle_extra=float(best.hurdle_extra))
    # refit table on all of 2021-23 with the chosen params
    p["lost_edges"], p["margin_edges"] = edges_for(f[is_train], p)
    tab = fit_table(f[is_train], targets[p["horizon_h"]], p)
    with open(os.path.join(HERE, "model.pkl"), "wb") as fh:
        pickle.dump({"params": p, "table": tab}, fh)
    tab.to_csv(os.path.join(HERE, "bucket_table.csv"))
    print("\nParams:", json.dumps(p, default=float))

    tr_train = make_trades(ev[is_train].reset_index())
    tr_val = make_trades(ev[is_val].reset_index())
    _, btr = select_events(f[is_train], p, tab)
    traded = tab.loc[btr.unique()].assign(train_trades_signalled=btr.value_counts())
    print("\nTraded buckets (table fit 2021-23; mean_ev/se in GBP/MWh%s):\n" % (" per GBP100 of p_avg30" if p["normalise"] else ""),
          traded.sort_values("mean_ev", ascending=False).round(2).to_string())
    tr_train.to_parquet(os.path.join(HERE, "trades_train.parquet")); tr_val.to_parquet(os.path.join(HERE, "trades_val.parquet"))
    out = {"train_s0": score(tr_train, "train"), "train_s3": score(tr_train, "train", slippage=3.0)}
    if "--no-val" not in sys.argv:
        out.update({"val_s0": score(tr_val, "val"), "val_s3": score(tr_val, "val", slippage=3.0)})
    for k_, v in out.items(): print(k_, v)
    json.dump(out, open(os.path.join(HERE, "results.json"), "w"), indent=1, default=float)
    print(f"runtime {time.time()-t0:.0f}s")

if __name__ == "__main__":
    import warnings; warnings.filterwarnings("ignore")
    main()
