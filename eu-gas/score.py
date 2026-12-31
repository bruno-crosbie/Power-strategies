"""Replay past winters. `python score.py dev` chooses the version, `python score.py unseen` scores it once."""
import sys, json
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd
from model import *
D = load(); G = pd.read_csv(DATA / "gfs_forecasts.csv", parse_dates=["run", "day"])


def one(a):
    w, m, v = a; o = origin_date(w, m); end = pd.Timestamp(w + 1, 3, 31); x = D.loc[o:end]
    d = D.copy(); d.loc[o:, ["storage", "draw", "lng", "call", "pct", "temp", "wind", "hdd"]] = np.nan
    f = run(d, o, w, v); act = D.storage[end]
    r = dict(winter=w, month=m, version=v, actual=act, cap=D.capacity[end], point=f["point"], p10=f["p10"], p90=f["p90"], sd=f["sd"], **baselines(D, o, w))
    k = dict(spread=False)
    r["weather"] = run(d, o, w, v, temps=x.temp.values, wind=x.wind.values, **k)["point"]
    r["lngknown"] = run(d, o, w, v, lng=x.lng.values, **k)["point"]
    r["both"] = run(d, o, w, v, temps=x.temp.values, wind=x.wind.values, lng=x.lng.values, **k)["point"]
    g = G[(G.run == o)].sort_values("day").temp.values[:10]
    if len(g) == 10: r["gfs"] = run(d, o, w, v, gfs=g, **k)["point"]
    return r


def summary(t, cols):
    return pd.DataFrame({c: {"mae": (t[c] - t.actual).abs().mean(), "bias": (t[c] - t.actual).mean(), "n": t[c].notna().sum()} for c in cols if c in t}).T.round(1)


if __name__ == "__main__":
    dev = sys.argv[1] == "dev"; W = range(2018, 2022) if dev else range(2022, 2026)
    V = list(VERSIONS) if dev else sys.argv[2:3]
    with ProcessPoolExecutor(4) as ex: t = pd.DataFrame(ex.map(one, [(w, m, v) for v in V for w in W for m in (11, 12, 1, 2, 3)]))
    t.to_csv(DATA / f"replay_{sys.argv[1]}.csv", index=False)
    for v in V:
        q = t[t.version == v]; print(v, "inside 80%% range: %.0f%%" % (100 * ((q.actual >= q.p10) & (q.actual <= q.p90)).mean()))
        print(summary(q, ["point", "B1", "B2", "B3", "weather", "lngknown", "both", "gfs"]))
    print(t[t.version == V[0]].round(0).to_string())
