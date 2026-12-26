"""RULES.md Test 2: does knowing the company improve the forecast of when a failed unit returns?"""
import json

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from fetch import DATA, HERE
from model import fleet

RES = HERE / "results"
CUT1, CUT2, END = [pd.Timestamp(x, tz="UTC") for x in ("2023-01-01", "2024-01-01", "2026-10-01")]
H = np.array([2, 6, 12, 24, 48, 96, 240, 1441])


def sample():
    b = pd.read_parquet(DATA / "big.parquet")
    b = b[(b.unavailabilityType == "Unplanned") & b.down.notna()].copy()
    b = b.sort_values("publishTime").drop_duplicates(["u", "down"])                     # first notice of each real outage
    last = pd.to_datetime(pd.Timestamp("2026-12-24"))
    end = b.ret.fillna(b.down + pd.Timedelta("90D")).clip(upper=last)
    ref = b[["publishTime", "eventStartTime"]].max(axis=1).dt.tz_convert(None)
    b["stated_h"] = (b.joined_end.dt.tz_convert(None) - ref).dt.total_seconds() / 3600
    b = b[b.stated_h.between(2, 1440)]
    ref, end = ref[b.index], end[b.index]
    b["actual_h"] = ((end - ref).dt.total_seconds() / 3600).clip(upper=90 * 24)
    b = b[(b.actual_h > .5) & (b.publishTime < END)]                                     # already back when the notice came out: nothing to forecast
    fl = fleet().set_index("u")
    b["owner"], b["station"], b["kind"] = b.u.map(fl.owner), b.u.map(fl.station), b.u.map(fl.kind)
    b["y"] = np.log(b.actual_h / b.stated_h)
    b["band"] = np.digitize(b.stated_h, H)
    # last overruns of the same unit, only those already over when the notice was published
    prev = []
    for (u, t) in zip(b.u, b.publishTime):
        q = b[(b.u == u) & (b.ret < t.tz_convert(None))].y.tail(3)
        prev.append(q.mean() if len(q) else np.nan)
    b["prev"] = prev
    return b.reset_index(drop=True)


def shrink(tr, base, k):
    r = (tr.y - base(tr)).groupby(tr.owner).agg(["sum", "size"])
    return r["sum"] / (r["size"] + k)


def fit(tr, k=10, leaf=20, it=80):
    med = tr.groupby("band").y.median()
    allm = tr.y.median()
    base = lambda d: d.band.map(med).fillna(allm)
    s = shrink(tr, base, k)
    cats = {c: {v: i for i, v in enumerate(sorted(tr[c].astype(str).unique()))} for c in ("owner", "kind", "cause_group")}

    def X(d):
        z = pd.DataFrame({c: d[c].astype(str).map(m) for c, m in cats.items()})
        z["ls"], z["prev"] = np.log(d.stated_h), d.prev
        z["hr"], z["mo"], z["lag"] = d.publishTime.dt.hour, d.publishTime.dt.month, d.lag_h.clip(-48, 48)
        return z.astype(float)
    gb = HistGradientBoostingRegressor(loss="absolute_error", max_iter=it, learning_rate=.05, min_samples_leaf=leaf, max_leaf_nodes=8, random_state=0).fit(X(tr), tr.y)
    return {"stated": lambda d: np.zeros(len(d)), "one factor": lambda d: base(d).values,
            "company factor": lambda d: (base(d) + d.owner.map(s).fillna(0)).values, "trees": lambda d: gb.predict(X(d))}


def score(d, p):
    e = np.abs(d.y - p)
    return e, float(e.mean()), float(np.median(np.abs(np.exp(p) * d.stated_h - d.actual_h)))


if __name__ == "__main__":
    b = sample()
    tr, va, te = b[b.publishTime < CUT1], b[(b.publishTime >= CUT1) & (b.publishTime < CUT2)], b[b.publishTime >= CUT2]
    print("outages: fit", len(tr), "choose", len(va), "unseen", len(te))
    ks = {k: score(va, fit(tr, k=k)["company factor"](va))[1] for k in (5, 10, 20, 40)}
    ls = {(l, i): score(va, fit(tr, leaf=l, it=i)["trees"](va))[1] for l in (15, 30, 60) for i in (40, 80, 160)}
    k, (leaf, it) = min(ks, key=ks.get), min(ls, key=ls.get)
    print("chosen on 2023:", k, leaf, it, {n: round(score(va, f(va))[1], 3) for n, f in fit(tr, k, leaf, it).items()})
    m = fit(b[b.publishTime < CUT2], k, leaf, it)
    res, errs = {}, {}
    for n, f in m.items():
        p = f(te)
        errs[n], a, h = score(te, p)
        res[n] = dict(log_error=round(a, 3), median_hours=round(h, 1), within_25pct=round(float((np.abs(np.exp(p) * te.stated_h / te.actual_h - 1) < .25).mean()), 3))
    mth = te.publishTime.dt.strftime("%Y-%m")
    for n in ("one factor", "company factor", "trees"):
        ref = "stated" if n == "one factor" else "one factor"
        g = (errs[ref] - errs[n]).groupby(mth).sum()
        res[n]["t_vs_" + ref.replace(" ", "_")] = round(float(g.mean() / g.std() * np.sqrt(len(g))), 2)
    print(json.dumps(res, indent=1))
    (RES / "return_test.json").write_text(json.dumps(dict(n=[len(tr), len(va), len(te)], chosen=[k, leaf, it], unseen=res), indent=1))
