"""Weekly forecast record: scores finished weeks, writes the newest nuclear and reservoir forecasts once, updates docs/hydro-nuclear/data/latest.json.

  python hydro-nuclear/fetch.py && python hydro-nuclear/live.py
"""
import json
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

import hydro as Y
import nuclear as N
from data import CC, DATA, HERE

LIVE = HERE / "results/live"; LIVE.mkdir(parents=True, exist_ok=True); OUT = HERE.parent / "docs/hydro-nuclear/data"; OUT.mkdir(parents=True, exist_ok=True)
NAME = {"NO": "Norway", "SE": "Sweden", "FI": "Finland", "CH": "Switzerland", "AT": "Austria", "FR": "France", "IT": "Italy"}


def append(name, new, keys):
    """Forecasts already in the record are never changed."""
    f = LIVE / f"{name}.csv"
    if f.exists():
        old = pd.read_csv(f, dtype=str); k = lambda d: d[keys].astype(str).agg("|".join, axis=1); new = new[~k(new).isin(set(k(old)))]
        new = pd.concat([old, new.astype(str)])
    new.to_csv(f, index=False); return pd.read_csv(f)


def main():
    now = pd.Timestamp.now(tz="UTC").tz_localize(None)
    o = N.run(first=str((now - pd.Timedelta(days=15)).date()), save=False); d = o.dec.max(); x = o[o.dec == d]
    log = append("nuclear", x.assign(made=now.strftime("%Y-%m-%dT%H:%MZ"), dec=x.dec.dt.date, week=x.week.dt.date)[["dec", "made", "h", "week", "N0", "N1", "N2", "q10", "q90"]].round(0), ["dec", "h"])
    notes, units = N.load(); fin = N.asof(notes, 1e9); days = np.arange(np.floor(notes.pub.max()) - 400, np.floor(notes.pub.max())); a, _ = N.fleet(fin, units, days)
    act = pd.Series(a.sum(0), pd.to_datetime(days, unit="D")); wk = act.resample("W-SUN").agg(["mean", "count"]); wk = wk[wk["count"] == 7]["mean"]; wk.index -= pd.Timedelta(days=6)
    log["actual"] = pd.to_datetime(log.week).map(wk); done = log.dropna(subset=["actual"]); done = done[pd.to_datetime(done.made).dt.tz_localize(None) < pd.to_datetime(done.week)]
    ns = {str(h): [len(g), *(round(float((g[k] - g.actual).abs().mean())) for k in ("N0", "N1", "N2"))] for h, g in done.groupby("h") if h in N.HOR}
    nuc = {"dec": str(d.date()), "week": [str(q.date()) for q in x.week], **{k: [int(round(v)) for v in x[c]] for k, c in (("said", "N0"), ("mid", "N2"), ("lo", "q10"), ("hi", "q90"))},
           "past": [[str(i.date()), int(v)] for i, v in wk.items()], "units": N.reactors(), "score": ns}

    s, w = Y.series(), Y.states(until=now.normalize()); first = [str((s[c].last_valid_index() - pd.Timedelta(days=1)).date()) for c in CC]; err = json.loads((HERE / "results/hydro_bands.json").read_text())
    with ProcessPoolExecutor(4) as ex: h = pd.concat(ex.map(Y.one, CC, [s[c] for c in CC], [w[c] for c in CC], first), ignore_index=True)
    h = h[h.dec == h.groupby("c").dec.transform("max")]; h["level"] = (h.dec - pd.Timedelta(days=4)).dt.date
    log = append("reservoirs", h.assign(made=now.strftime("%Y-%m-%dT%H:%MZ"), week=h.week.dt.date)[["c", "level", "made", "h", "week", "now", "H0", "H3"]].round(4), ["c", "level", "h"])
    log["actual"] = [s[c].get(pd.Timestamp(t), np.nan) for c, t in zip(log.c, log.week)]; done = log.dropna(subset=["actual"]); done = done[pd.to_datetime(done.made).dt.tz_localize(None) < pd.to_datetime(done.week)]
    hs = {str(q): [len(g), *(round(100 * float((g[k] - g.actual).abs().mean()), 2) for k in ("H0", "H3"))] for q, g in done.groupby("h") if q in N.HOR}
    cap = pd.read_csv(DATA / "capacity.csv", index_col=0).iloc[:, 0]; hyd = {}
    for c, g in h.groupby("c"):
        b = np.array(err[c]); g = g.sort_values("h"); r = lambda v: [round(100 * float(q), 1) for q in v]
        hyd[c] = {"name": NAME[c], "cap": round(float(cap[c]), 1), "date": str(g.level.iloc[0]), "now": round(100 * g.now.iloc[0], 1), "week": [str(q.date()) for q in g.week], "normal": r(g.normal), "mid": r(g.H3), "lo": r((g.H3 + b[:, 0]).clip(0)), "hi": r((g.H3 + b[:, 1]).clip(upper=1)),
                  "short": round(float((Y.normal(s[c], pd.Timestamp(g.level.iloc[0]))([pd.Timestamp(g.level.iloc[0])])[0] - g.now.iloc[0]) * cap[c]), 1), "past": [[str(i.date()), round(100 * float(v), 1)] for i, v in s[c].dropna()[-60:].items()], "snow": round(float(g.snow.iloc[0]), 2)}
    (OUT / "latest.json").write_text(json.dumps({"made": now.strftime("%Y-%m-%dT%H:%MZ"), "nuclear": nuc, "hydro": hyd, "hydro_score": hs, "weather_to": {c: str(q.p.last_valid_index().date()) for c, q in Y.states().items()}}, separators=(",", ":")))
    print("nuclear", nuc["dec"], nuc["said"][:3], nuc["mid"][:3], "| reservoirs", {c: (v["date"], v["now"], v["short"]) for c, v in hyd.items()}, "| scored", ns, hs)


if __name__ == "__main__":
    main()
