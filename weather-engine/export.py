"""Turns the finished backtest into the files other code reads.

  results/history_auction.parquet, history_noon.parquet, history_2h.parquet    forecasts exactly as they would have been made, for backtests
  results/history2_*.parquet                                                   the same for version 2
  docs/weather/data/summary.json, replay.json                                  the page
"""
from __future__ import annotations

import json
import pickle

import numpy as np
import pandas as pd

import market
import model
import nowcast
import study
from sites import WIND

OUT = study.HERE.parent / "docs" / "weather" / "data"
T = ("wind", "solar", "demand", "residual")


def table(fr, o):
    parts = []
    for n in T:
        x = o[n]
        d = pd.DataFrame({c: nowcast.series(x, c, fr.idx, fr.ok) for c in ("op", "p", "miss", "conf")})
        for c, j in (("q10", 1), ("q25", 4), ("q75", 14), ("q90", 17)):
            d[c] = nowcast.series(x["q"][..., j], None, fr.idx, fr.ok)
        parts.append(d.add_prefix(n + "_"))
    d = pd.concat(parts, axis=1)
    return d[d.wind_miss.notna()].round(0).astype("float32")


def tables(fr, runs, now, h, stem):
    A, N = table(fr, runs[9]), table(fr, runs[12])
    k2 = pd.concat([pd.DataFrame({"op": x["op"], "p": x["p"], "miss": x["miss"], "q10": x["q"][:, 1], "q90": x["q"][:, 17]}, index=h.index).add_prefix(n + "_") for n, x in now[2].items()], axis=1)
    for d, issue in ((A, "auction"), (N, "noon"), (k2[k2.wind_miss.notna()].round(0).astype("float32"), "2h")):
        d.to_parquet(study.RES / f"{stem}_{issue}.parquet", compression="zstd")
    return A, N


def second(s):
    """Version 2: its history files, and its scores next to version 1."""
    z = pickle.load(open(market.DATA / "runs2.pkl", "rb"))
    _, N = tables(z["fr"], z["runs"], z["now"], z["h"], "history2")
    s["v2"] = json.loads((study.RES / "backtest2.json").read_text())
    f = study.RES / "backtest2_without_2025_models.json"
    if f.exists():
        s["v2"]["without"] = json.loads(f.read_text())
    s["v2"]["monthly"] = {}
    h = z["h"].reindex(N.index)
    for n, y in {"wind": h.wind, "solar": h.solar, "demand": h.demand, "residual": h.demand - h.wind}.items():
        d = pd.DataFrame({"y": y, "p": N[n + "_p"], "op": N[n + "_op"]}).dropna()
        d = d[(d.op > 0) | (n != "solar")]
        s["v2"]["monthly"][n] = (d.p - d.y).abs().groupby(d.index.strftime("%Y-%m")).mean()[s["monthly"][n]["m"]].round().astype(int).tolist()
    o = z["runs"][12]["wind"]
    w = pd.DataFrame(o["weights"][:, :-1], index=z["fr"].days, columns=o["names"])["2025":].fillna(0)
    s["v2"]["weights"] = w.mean().round(3).to_dict()


def main():
    z = pickle.load(open(market.DATA / "runs.pkl", "rb"))
    fr, runs, now, h = z["fr"], z["runs"], z["now"], z["h"]
    res = json.loads((study.RES / "backtest.json").read_text())
    A, N = tables(fr, runs, now, h, "history")

    h = h.reindex(N.index)
    y = pd.DataFrame({"wind": h.wind, "solar": h.solar, "demand": h.demand, "residual": h.demand - h.wind})
    s = {"last_day": res["last_day"], "backtest": res}
    h.index.name = None
    # misses by month
    s["monthly"] = {}
    for n in T:
        d = pd.DataFrame({"y": y[n], "op": N[n + "_op"], "p": N[n + "_p"]}).dropna()
        d = d[(d.op > 0) | (n != "solar")]
        g = pd.DataFrame({"op": (d.op - d.y).abs(), "p": (d.p - d.y).abs()}).groupby(d.index.strftime("%Y-%m")).mean()["2021-06":]
        s["monthly"][n] = {"m": list(g.index), "op": g.op.round().astype(int).tolist(), "p": g.p.round().astype(int).tolist()}
    # where the operator's wind forecast goes wrong: output level against UK hour
    d = pd.DataFrame({"y": y.wind, "op": N.wind_op, "p": N.wind_p, "cap": h.wind_cap}).dropna()
    loc = d.index.tz_convert("Europe/London")
    d["e"], d["ep"] = d.op - d.y, d.p - d.y
    lev, hr = np.clip((d.op / d.cap * 10).astype(int), 0, 8), loc.hour // 2 * 2
    p = lambda v, f: d.assign(v=v).pivot_table(index=lev, columns=hr, values="v", aggfunc=f)
    s["map"] = {"levels": [f"{i * 10}-{i * 10 + 10}%" for i in range(9)], "hours": sorted(set(hr)), "miss": p(d.e.abs(), "mean").round(0).values.tolist(),
                "bias": p(d.e, "mean").round(0).values.tolist(), "engine": p(d.ep.abs(), "mean").round(0).values.tolist(), "n": p(d.e, "size").values.tolist()}
    s["season"] = {n: [round(float(v)) for v in pd.DataFrame({"e": (y[n] - N[f"{n}_op"])}).groupby(N.index.month).e.apply(lambda x: x.abs().mean())] for n in ("wind", "solar", "demand")}
    # warning signs: how large the operator's miss was when each was high
    o, m = runs[12]["wind"], fr.years(2022, 2026) & np.isfinite(runs[12]["wind"]["miss"]) & np.isfinite(runs[12]["wind"]["y"])
    miss = np.abs(o["op"] - o["y"])
    s["signs"] = []
    for nm, x in zip(("Ensemble spread", "Weather models disagree", "Fast change in output", "Middle of the output range", "Large misses in the last 10 days"), o["signs"]):
        v = x[m]
        c = np.digitize(v, np.nanquantile(v, [.2, .8]))
        s["signs"].append({"name": nm, "low": round(float(np.nanmean(miss[m][c == 0]))), "high": round(float(np.nanmean(miss[m][c == 2])))})
    dis = np.abs(o["p"] - o["op"])
    c = np.digitize(dis[m], np.nanquantile(dis[m], [.2, .8]))
    s["signs"].append({"name": "Engine disagrees with the operator", "low": round(float(miss[m][c == 0].mean())), "high": round(float(miss[m][c == 2].mean()))})
    s["signs"].sort(key=lambda r: r["low"] - r["high"])
    # calibration
    q, mm = o["q"], fr.years(2025, 2026) & np.isfinite(o["y"]) & np.isfinite(o["q"]).all(-1)
    s["calib"] = {"stated": [float(v) for v in model.QS], **{n: [round(float((runs[12][n]["y"] <= runs[12][n]["q"][..., j])[mm & runs[12][n].get("sun", mm) & np.isfinite(runs[12][n]["y"]) & np.isfinite(runs[12][n]["q"]).all(-1)].mean()), 3) for j in range(len(model.QS))] for n in T}}
    # blend weights through time, monthly
    s["weights"] = {}
    for n in ("wind", "solar"):
        w = pd.DataFrame(runs[12][n]["weights"][:, :-1], index=fr.days, columns=runs[12][n]["names"])["2022":]
        w = w.fillna(0).resample("MS").mean()
        s["weights"][n] = {"m": [f"{d:%Y-%m}" for d in w.index], **{c: w[c].round(3).tolist() for c in w}}
    sw = [W[-1] for W in runs[12]["wind"]["sites"].values() if np.isfinite(W[-1]).all()]
    s["sites"] = [{"name": a, "lat": b[0], "lon": b[1], "w": round(float(v), 4)} for (a, b), v in zip(WIND.items(), np.mean(sw, 0))]
    # days for the animation: spread over the test, from calm to windy
    s["demo"] = []
    o = runs[12]["wind"]
    names = {"operator": "Operator", "gefs": "US ensemble", "ens": "ECMWF ensemble", "gfs": "US GFS", "aifs": "ECMWF AI model"}
    for day in ("2026-12-05", "2026-11-14", "2026-10-15", "2026-09-20", "2026-07-08", "2026-06-02", "2026-04-11", "2026-02-18", "2025-12-09", "2025-10-04"):
        i = int(np.where(fr.days == day)[0][0])
        k, J = fr.ok[i], lambda v: [None if not np.isfinite(x) else int(round(float(x))) for x in v]
        w = o["weights"][i]
        s["demo"].append({"day": day, "experts": [{"name": names[m], "w": None if not np.isfinite(w[j]) else round(float(w[j]), 3), "v": J(o["experts"][i][k][:, j])} for j, m in enumerate(o["names"])],
                          "p": J(o["p"][i][k]), "q10": J(o["q"][i][k][:, 1]), "q90": J(o["q"][i][k][:, 17]), "q25": J(o["q"][i][k][:, 4]), "q75": J(o["q"][i][k][:, 14]), "y": J(o["y"][i][k]),
                          "conf": J(o["conf"][i][k]), "cap": int(h.wind_cap.reindex([fr.idx[i * 26 + 12]]).iloc[0])})
    # what a miss does to price
    r = pd.DataFrame({"miss": (y.residual - N.residual_op) / 1000, "gap": h.mid - h.da, "imb": h.sip - h.da}).dropna()
    r = r[r.gap.abs() < 500]
    r["b"] = np.clip(np.round(r.miss), -4, 4)
    g = r.groupby("b").agg(gap=("gap", "mean"), imb=("imb", "mean"), n=("gap", "size"))
    s["price"] = {"gw": g.index.astype(int).tolist(), "gap": g.gap.round(1).tolist(), "imb": g.imb.round(1).tolist(), "n": g.n.tolist(),
                  "slope": {k: round(float(np.polyfit(v.miss, v.gap, 1)[0]), 1) for k, v in r.groupby(r.index.year)}}
    cf = pd.DataFrame({"c": np.clip(N.residual_conf // 20, 0, 4), "gap": (h.mid - h.da).abs(), "da": h.da}).dropna()
    s["price"]["by_conf"] = [[int(k), round(float(v), 1)] for k, v in cf[cf.index.year >= 2025].groupby("c").gap.mean().items()]
    second(s)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(s, separators=(",", ":")))
    R = N[N.index >= "2024-12-31 23:00+00:00"]
    R = R.reindex(pd.date_range(R.index[0], R.index[-1], freq="h"))
    L = lambda v: [None if not np.isfinite(x) else int(x) for x in v]
    rep = {"t0": f"{R.index[0]:%Y-%m-%dT%H:%MZ}", **{n: {**{c: L(R[f"{n}_{c}"]) for c in ("op", "p", "q10", "q90", "conf")}, "y": L(y[n].reindex(R.index).round())} for n in T}}
    (OUT / "replay.json").write_text(json.dumps(rep, separators=(",", ":")))
    print({f.name: f.stat().st_size // 1000 for f in [*OUT.glob("*.json"), *study.RES.glob("*.parquet")]})


if __name__ == "__main__":
    main()
