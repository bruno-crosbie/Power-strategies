"""Version 2 against version 1 on the same hours.

  python study2.py LAST_DAY [names of models to leave out, comma separated]
Writes results/backtest2.json and data/runs2.pkl, or results/backtest2_without_2025_models.json when models are left out. Needs data/runs.pkl from study.py.
"""
from __future__ import annotations

import gc
import json
import pickle
import sys

import numpy as np
import pandas as pd

import farmwind
import integrate
import market
import model
import nowcast
import study
import units
from farms import REGION

LAGS = {9: dict(gefs=0, ens=1, gfs=0, aifs=0, ukv=0, aifsens=1), 12: dict(gefs=0, ens=0, gfs=0, aifs=0, ukv=0, aifsens=0),
        "today": dict(gefs=-1, ens=-1, gfs=-1, aifs=-1, ukv=-1, aifsens=-1)}
T = ("wind", "solar", "demand", "residual")


def features(days, issue, drop=()):
    f = {m: farmwind.features(m, days, lag) for m, lag in LAGS[issue].items() if m not in drop}
    return {m: x for m, x in f.items() if x is not None}


def blends(o, fr):
    return {n: nowcast.series(o[n], "p", fr.idx, fr.ok) for n in ("wind", "demand", "solar")}


def compare(a, b, mask):
    """Both versions on the hours where both have a range."""
    n = len(b["p"])
    y, m = b["y"], mask & np.isfinite(b["y"]) & np.isfinite(a["q"][:n]).all(-1) & np.isfinite(b["q"]).all(-1) & np.isfinite(b["op"])
    if "sun" in b:
        m = m & b["sun"]
    if not m.any():
        return None
    ea, eb, eo = np.abs(a["p"][:n] - y), np.abs(b["p"] - y), np.abs(b["op"] - y)
    if y.ndim == 2:
        day = lambda x: pd.Series([x[i][m[i]].mean() if m[i].any() else np.nan for i in range(n)])
    else:
        day = lambda x: pd.Series(np.where(m, x, np.nan)).groupby(np.arange(n) // 24).mean()
    j = lambda q: int(np.argmin(abs(model.QS - q)))
    cov = {str(int(round((v - u) * 100))): round(float(((y >= b["q"][..., j(u)]) & (y <= b["q"][..., j(v)]))[m].mean()), 3) for u, v in ((.25, .75), (.1, .9), (.05, .95))}
    return {"hours": int(m.sum()), "op": round(float(eo[m].mean()), 1), "v1": round(float(ea[m].mean()), 1), "v2": round(float(eb[m].mean()), 1), "gain": round(float(1 - eb[m].mean() / ea[m].mean()), 3),
            "t": round(study.t_stat(day(ea - eb)), 1), "cut": round(float(1 - eb[m].mean() / eo[m].mean()), 3), "t_op": round(study.t_stat(day(eo - eb)), 1), "cover": cov,
            "width80_v1": round(float((a["q"][:n][..., j(.9)] - a["q"][:n][..., j(.1)])[m].mean())), "width80": round(float((b["q"][..., j(.9)] - b["q"][..., j(.1)])[m].mean()))}


def imbalance(h, two):
    """Price check B of RULES.md with version 2 inputs, same threshold and same rules."""
    hh = pd.read_parquet(market.DATA / "half_hourly.parquet")
    hh = hh[(hh.index >= "2021-06-01") & (hh.index < h.index[-1])]
    d = integrate.imbalance_table(hh, {n: {c: pd.Series(x[c], h.index) for c in ("p", "op", "miss")} for n, x in two.items()})
    pick = {k: integrate.EXTRA[k] for k in ("base", "+ wind and demand parts")}
    return {k: integrate.check_imbalance(d, .15, *p, pick) for k, p in {"tune": ("2022-01-01", "2024-12-01"), "test": ("2025-01-01", f"{h.index[-1]:%Y-%m}-01")}.items()}


def main(end, drop=(), save=True):
    fr = study.Frame("2021-01-01", end)
    old = pickle.load(open(market.DATA / "runs.pkl", "rb"))
    periods = {k: v for k, v in study.PERIODS.items() if v[0] <= int(end[:4])}
    runs, out = {}, {"last_day": end, "left_out": list(drop)}
    for k in (9, 12, "today"):
        f = features(fr.days, k, drop)
        runs[k] = model.run(fr.days, fr.ok, fr.col, f, 9 if k == 9 else 12, model.SET2)
        del f
        gc.collect()
        a = old["runs"][k] if k != "today" else old["today"]
        out[f"issue_{k}"] = {n: {p: compare(a[n], runs[k][n], fr.years(*y)) for p, y in periods.items()} for n in T}
        print(k, {n: out[f"issue_{k}"][n] and [(p, x["v1"], x["v2"], x["t"]) for p, x in out[f"issue_{k}"][n].items() if x] for n in T}, flush=True)
    if not save:                                                                # the comparison of weather models needs only the day-ahead forecasts
        (study.RES / "backtest2_without_2025_models.json").write_text(json.dumps(out, indent=1))
        return out
    h = old["h"]
    h = h[h.index <= pd.Timestamp(end, tz="UTC") + pd.Timedelta(hours=23)]
    now = nowcast.run(h, blends(runs[12], fr), blends(runs["today"], fr), declared=units.declared(), regions=np.array(REGION))
    year = h.index.year.values
    out["within_day"] = {str(k): {n: {p: compare(old["now"][k][n], x[n], (year >= y[0]) & (year <= y[1])) for p, y in periods.items()} for n in x} for k, x in now.items()}
    print({k: [(n, x["tune"]["v1"], x["tune"]["v2"], x["tune"]["t"]) for n, x in v.items()] for k, v in out["within_day"].items()}, flush=True)
    out["price_B"] = imbalance(h, now[2])
    if save:
        (study.RES / "backtest2.json").write_text(json.dumps(out, indent=1, default=float))
        pickle.dump(dict(fr=fr, runs=runs, now=now, h=h), open(market.DATA / "runs2.pkl", "wb"), protocol=5)
    return out


if __name__ == "__main__":
    import warnings
    warnings.filterwarnings("ignore")
    import study2
    study2.main(sys.argv[1], sys.argv[2].split(",") if len(sys.argv) > 2 else (), save=len(sys.argv) <= 2)
