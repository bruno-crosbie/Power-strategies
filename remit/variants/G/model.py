"""Variant G: early-return short (and its mirror, extension long), traded on REMIT revisions.

For each unplanned production outage we compare every revision with the one before it.
EARLY RETURN: the new revision says capacity the market expected to be missing until prev eventEndTime
  is back sooner (end moved earlier, event closed, or availableCapacity restored). We SHORT
  (size < 0) from the revision's publishTime up to the previously announced end.
EXTENSION (mirror): the unit was due back about now, but the revision pushes eventEndTime later
  by a meaningful amount. We go LONG from the revision's publishTime up to the new end.
Only fields of the revision pair (both published at/before the signal) and day-ahead margin_fc are used.
Grid fit on 2021-22, picked on 2023 (inner validation), val 2024 scored once.
"""
import sys, os, json, itertools, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, __import__("os").environ.get("REMIT_HOME", "/home/user/remit") + "/harness")
from evaluate import score
D = __import__("os").environ.get("REMIT_DATA", __import__("os").environ.get("REMIT_DATA", "/mnt/project-files/remit/data")) + "/"
PARAMS_FILE = os.path.join(HERE, "chosen_params.json")
SIZE = 25.0
_hh = None


def margin():
    global _hh
    if _hh is None:
        _hh = pd.read_parquet(D + "hh_features.parquet", columns=["t", "margin_fc"]).set_index("t").sort_index().margin_fc
    return _hh


def load_revisions(end=None):
    r = pd.read_parquet(D + "remit_all_revisions.parquet",
                        columns=["mrid", "revisionNumber", "publishTime", "createdTime", "eventType", "unavailabilityType",
                                 "fuelType", "assetId", "eventStatus", "eventStartTime", "eventEndTime", "lost_mw"])
    if end is not None:
        r = r[r.publishTime < end]
    return r


def revision_pairs(rev):
    """One row per (previous revision, current revision) of the same unplanned production outage."""
    r = rev[(rev.eventType == "Production unavailability") & (rev.unavailabilityType == "Unplanned")].copy()
    r["createdTime"] = pd.to_datetime(r.createdTime, utc=True, errors="coerce")
    r = r[r.publishTime.notna() & r.eventEndTime.notna() & r.eventStartTime.notna()]
    r = r.sort_values(["mrid", "publishTime", "revisionNumber"])
    g = r.groupby("mrid", sort=False)
    p = r.copy()
    for c in ["publishTime", "eventStatus", "eventStartTime", "eventEndTime", "lost_mw", "revisionNumber"]:
        p["prev_" + c] = g[c].shift(1)
    p = p[p.prev_publishTime.notna()].copy()
    t = p.publishTime
    p["entry"] = (t + pd.Timedelta("15min")).dt.ceil("30min")
    lag = (p.publishTime - p.createdTime).dt.total_seconds().abs() / 60
    p["ts_ok"] = (lag.isna() | (lag <= 1440)) & (p.eventEndTime < t + pd.Timedelta(days=400))
    # capacity the CURRENT revision says is still missing from entry on (0 if closed/ended)
    closed = (p.eventStatus == "Inactive") | (p.eventEndTime <= p.entry)
    p["cur_lost_eff"] = np.where(closed, 0.0, p.lost_mw.fillna(0))
    p["prev_live"] = (p.prev_eventStatus == "Active") & (p.prev_eventEndTime > p.entry)
    p["returned_mw"] = p.prev_lost_mw.fillna(0) - p.cur_lost_eff          # back sooner than expected, MW
    p["rem_h"] = (p.prev_eventEndTime - p.entry).dt.total_seconds() / 3600   # expected-missing hours left
    p["ext_h"] = (p.eventEndTime - p.prev_eventEndTime).dt.total_seconds() / 3600
    p["new_rem_h"] = (p.eventEndTime - p.entry).dt.total_seconds() / 3600
    p["prev_due_h"] = (p.prev_eventEndTime - p.entry).dt.total_seconds() / 3600   # when the unit was due back
    return p[p.ts_ok & (p.eventStatus != "Dismissed")]


def held_margin(entry, end):
    m = margin(); i0 = m.index.searchsorted(entry); i1 = m.index.searchsorted(end); v = m.values
    out = np.full(len(entry), np.nan)
    for k in range(len(entry)):
        seg = v[i0[k]:max(i1[k], i0[k] + 1)]
        if np.isfinite(seg).any(): out[k] = np.nanmin(seg)
    return out


def short_signals(p, q):
    m = p.prev_live & (p.prev_eventStartTime <= p.entry + pd.Timedelta("1h")) & (p.prev_lost_mw >= q["min_lost"]) \
        & (p.returned_mw >= q["min_ret_frac"] * p.prev_lost_mw) & (p.rem_h >= q["min_rem_h"])
    s = p[m].copy()
    s["end_time"] = s.prev_eventEndTime
    s["size_mw"] = -SIZE
    return s


def long_signals(p, q):
    m = (p.eventStatus == "Active") & (p.cur_lost_eff >= q["min_lost"]) & (p.eventStartTime <= p.entry) \
        & (p.prev_due_h <= 1.0) & (p.prev_due_h >= -6.0) & (p.ext_h >= q["min_rem_h"]) & (p.new_rem_h >= 0.5)
    s = p[m].copy()
    s["end_time"] = s.eventEndTime
    s["size_mw"] = SIZE
    return s


def trades_from_pairs(p, params, start=None, end=None):
    if start is not None: p = p[p.publishTime >= start]
    if end is not None: p = p[p.publishTime < end]
    parts = []
    for side, fn in [("short", short_signals), ("long", long_signals)]:
        q = params.get(side)
        if not q: continue
        s = fn(p, q)
        if len(s) and q.get("max_margin") is not None:   # short only when system is loose / long only when tight
            stop = pd.concat([s.end_time, s.entry + pd.Timedelta(hours=q["horizon_h"])], axis=1).min(axis=1)
            mg = held_margin(pd.DatetimeIndex(s.entry), pd.DatetimeIndex(stop))
            s = s[(mg >= q["max_margin"]) if side == "short" else (mg <= q["max_margin"])]
        s = s.sort_values("publishTime").drop_duplicates("mrid").copy()   # first qualifying revision per outage
        s["horizon_h"] = q["horizon_h"]; s["side"] = side
        parts.append(s)
    cols = ["mrid", "size_mw", "horizon_h", "signal_time", "end_time", "side", "fuelType", "prev_lost_mw"]
    if not parts or sum(len(x) for x in parts) == 0:
        return pd.DataFrame(columns=cols)
    s = pd.concat(parts).rename(columns={"publishTime": "signal_time"})
    return s[cols].reset_index(drop=True)


def make_trades(revisions_df, params=None, start=None, end=None):
    """revisions_df: REMIT revisions (remit_all_revisions.parquet layout), only rows published up to 'now'.
    Returns trades (with signal_time / end_time) for revisions published in [start, end)."""
    if params is None:
        params = json.load(open(PARAMS_FILE))
    return trades_from_pairs(revision_pairs(revisions_df), params, start, end)


if __name__ == "__main__":
    COLS = ["mrid", "size_mw", "horizon_h", "signal_time", "end_time"]
    rev = load_revisions(end="2025-01-01")      # nothing from 2025 on is read
    P = revision_pairs(rev)
    rows = []
    grid = {"min_lost": [100, 200, 400], "min_ret_frac": [0.5, 0.9], "min_rem_h": [1, 3, 6], "horizon_h": [4, 12],
            "max_margin": [None, 5000]}
    for side in ["short", "long"]:
        for vals in itertools.product(*grid.values()):
            q = dict(zip(grid, vals))
            if side == "long":
                if q["min_ret_frac"] != 0.5: continue   # not used by long side
                q.pop("min_ret_frac")
            prm = {side: q}
            r1 = score(trades_from_pairs(P, prm, "2021-01-01", "2023-01-01")[COLS], "train")
            r2 = score(trades_from_pairs(P, prm, "2023-01-01", "2024-01-01")[COLS], "train")
            rows.append({"side": side, **q, "n_2122": r1["trades"], "pnl_2122": r1["pnl_gbp"], "gpm_2122": r1.get("gbp_per_mwh"),
                         "n_23": r2["trades"], "pnl_23": r2["pnl_gbp"], "gpm_23": r2.get("gbp_per_mwh"), "sh_23": r2.get("sharpe_ann")})
            print(rows[-1], flush=True)
    g = pd.DataFrame(rows); g.to_csv(os.path.join(HERE, "grid.csv"), index=False)

    # pick per side: positive on 2021-22 AND 2023, >= 20 trades/yr; best 2023 P&L, tie-break simplest (lowest horizon/no margin)
    chosen = {}
    for side in ["short", "long"]:
        ok = g[(g.side == side) & (g.pnl_2122 > 0) & (g.pnl_23 > 0) & (g.n_2122 >= 40) & (g.n_23 >= 20)]
        print(f"\n{side}: {len(ok)} combos positive in both 2021-22 and 2023")
        if ok.empty: continue
        print(ok.sort_values("pnl_23", ascending=False).head(8).to_string())
        best = ok.pnl_23.max()
        near = ok[ok.pnl_23 >= 0.9 * best].assign(cx=lambda d: d.max_margin.notna().astype(int)).sort_values(["cx", "pnl_23"], ascending=[True, False])
        c = near.iloc[0]
        q = {k: (None if pd.isna(c[k]) else (float(c[k]) if k != "horizon_h" else float(c[k]))) for k in grid if k in c and not (side == "long" and k == "min_ret_frac")}
        chosen[side] = q
    json.dump(chosen, open(PARAMS_FILE, "w"), indent=1)
    print("chosen:", chosen)

    t_tr = make_trades(rev, chosen, "2021-01-01", "2024-01-01")
    t_va = make_trades(rev, chosen, "2024-01-01", "2025-01-01")
    t_tr.to_parquet(os.path.join(HERE, "trades_train.parquet")); t_va.to_parquet(os.path.join(HERE, "trades_val.parquet"))
    cols = ["mrid", "size_mw", "horizon_h", "signal_time", "end_time"]
    out = {"train_s0": score(t_tr[cols], "train"), "train_s3": score(t_tr[cols], "train", slippage=3.0),
           "val_s0": score(t_va[cols], "val"), "val_s3": score(t_va[cols], "val", slippage=3.0)}
    for side in chosen:   # per-side breakdown
        for per, t in [("train", t_tr), ("val", t_va)]:
            out[f"{per}_{side}_s0"] = score(t[t.side == side][cols], per)
    for k, v in out.items(): print(k, v)
    json.dump(out, open(os.path.join(HERE, "results.json"), "w"), indent=1, default=str)
