"""Backtest. Settings are chosen on 2022-2024 only; `python study.py test` scores 2025-2026 once. See RULES.md."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import market
import model
import weather

HERE = Path(__file__).resolve().parent
RES = HERE / "results"
RES.mkdir(exist_ok=True)
LAGS = {9: dict(gefs=0, ens=1, gfs=0, aifs=0), 12: dict(gefs=0, ens=0, gfs=0, aifs=0)}


class Frame:
    def __init__(self, first, last):
        self.days = pd.date_range(first, last, freq="D")
        self.idx, self.ok = weather.slots(self.days)
        self.h = pd.read_parquet(market.DATA / "hourly.parquet")

    def col(self, name):
        return self.h[name].reindex(self.idx).values.reshape(self.ok.shape).astype("f8")

    def years(self, a, b):
        return self.ok & ((self.days.year >= a) & (self.days.year <= b))[:, None]


def features(fr, issue, models=None, cache=True):
    out = {}
    for m, lag in LAGS[issue].items():
        if models and m not in models:
            continue
        f = market.DATA / f"features_{m}_{lag}.npz"
        if cache and f.exists():
            z = np.load(f)
            out[m] = {k: z[k] for k in z.files}
        else:
            out[m] = weather.features(m, fr.days, lag)
            if cache:
                np.savez(f, **{k: v.astype("f2") if k == "pw" else v for k, v in out[m].items()})
        out[m]["pw"] = out[m]["pw"].astype("f4")
    return out


def t_stat(d, lags=7):
    d = pd.Series(d).dropna()
    v = d.var() + 2 * sum((1 - k / (lags + 1)) * d.cov(d.shift(k)) for k in range(1, lags + 1))
    return float(d.mean() / np.sqrt(v / len(d)))


def pinball(y, q):
    u = y[..., None] - q
    return np.maximum(model.QS * u, (model.QS - 1) * u).mean(-1)


def score(o, m):
    """Point, range and confidence scores on the hours in mask m."""
    q = o["q"]
    m = m & o.get("sun", m) & np.isfinite(o["y"]) & np.isfinite(o["p"]) & np.isfinite(o["op"]) & np.isfinite(q).all(-1)
    e, eo = np.abs(o["y"] - o["p"]), np.abs(o["y"] - o["op"])
    gain = np.array([np.nanmean((eo - e)[i][m[i]]) if m[i].any() else np.nan for i in range(len(m))])
    i = lambda x: int(np.argmin(abs(model.QS - x)))
    cov = {f"{int(round((b - a) * 100))}": round(float(((o["y"] >= q[..., i(a)]) & (o["y"] <= q[..., i(b)]))[m].mean()), 3) for a, b in ((.25, .75), (.1, .9), (.05, .95))}
    c = np.clip((o["conf"][m] // 20).astype(int), 0, 4)
    return {"hours": int(m.sum()), "mae": round(float(e[m].mean()), 1), "op_mae": round(float(eo[m].mean()), 1), "cut": round(float(1 - e[m].mean() / eo[m].mean()), 3),
            "rmse": round(float(np.sqrt((e[m] ** 2).mean())), 1), "op_rmse": round(float(np.sqrt((eo[m] ** 2).mean())), 1), "t": round(t_stat(gain), 1), "pinball": round(float(pinball(o["y"], q)[m].mean()), 1), "cover": cov,
            "width80": round(float((q[..., i(.9)] - q[..., i(.1)])[m].mean())),
            "by_conf": [[round(float(e[m][c == j].mean())), round(float(eo[m][c == j].mean()))] if (c == j).any() else None for j in range(4, -1, -1)]}


# ---------------------------------------------------------------- the full backtest
TARGETS = ("wind", "solar", "demand", "residual")
PERIODS = {"tune": (2022, 2024), "test": (2025, 2026), "2025": (2025, 2025), "2026": (2026, 2026)}


def week_ahead(fr):
    """Wind 1 to 6 days ahead from the two ensembles alone, runs available at 09:00 UK."""
    out = {}
    cap = fr.col("wind_cap")
    for a in range(6):
        f = {"gefs": weather.features("gefs", fr.days, a)} | ({"ens": weather.features("ens", fr.days, a + 1)} if a < 6 else {})
        col = lambda n: np.full(cap.shape, np.nan) if n.startswith("wind_op") else fr.col(n)
        o = model.run(fr.days, fr.ok, col, f, 9, full=False)["wind"]
        o["op"] = np.repeat(np.nanmean(np.where(fr.ok, model.back(o["y"] / cap, 2), np.nan), 1)[:, None], 26, 1) * cap        # simple rival: last known day
        out[a + 1] = {n: score(o, fr.years(*p)) for n, p in PERIODS.items()}
        out[a + 1]["cover_note"] = "op = mean of the last known day"
    return out


def hourly_series(fr, o):
    import nowcast
    return {n: {c: nowcast.series(x, c, fr.idx, fr.ok) for c in ("p", "op", "miss", "conf", "y")} for n, x in o.items()}


def main(end):
    import integrate
    import nowcast
    import pickle
    global PERIODS
    PERIODS = {k: v for k, v in PERIODS.items() if v[0] <= int(end[:4])}
    fr = Frame("2021-01-01", end)
    res, runs = {"last_day": end}, {}
    feats = {}
    for issue in (9, 12):
        feats[issue] = features(fr, issue)
        runs[issue] = o = model.run(fr.days, fr.ok, fr.col, feats[issue], issue)
        res[f"issue_{issue}"] = {n: {k: score(x, fr.years(*p)) for k, p in PERIODS.items()} for n, x in o.items()}
        res[f"issue_{issue}"]["experts"] = {n: {m: {k: _expert(o[n], j, fr.years(*p)) for k, p in PERIODS.items()} for j, m in enumerate(o[n]["names"])} for n in ("wind", "solar")}
    if "test" in PERIODS:
        model.FREEZE = int(np.where(fr.days == "2024-12-31")[0][0])
        o = model.run(fr.days, fr.ok, fr.col, feats[12], 12)
        model.FREEZE = None
        res["learning_stopped"] = {n: {k: score(x, fr.years(*PERIODS[k])) for k in ("test", "2025", "2026")} for n, x in o.items()}
    del feats
    print("day-ahead done", flush=True)
    today = model.run(fr.days, fr.ok, fr.col, {m: weather.features(m, fr.days, -1) for m in ("gefs", "ens", "gfs", "aifs")}, 12)
    S = lambda o: {n: nowcast.series(o[n], "p", fr.idx, fr.ok) for n in ("wind", "demand")}
    h = fr.h[(fr.h.index >= "2021-01-01") & (fr.h.index < pd.Timestamp(end, tz="UTC") + pd.Timedelta(days=1))]
    now = nowcast.run(h, S(runs[12]), S(today))
    res["within_day"] = {k: {n: {p: _now_score(x, h.index, *PERIODS[p]) for p in PERIODS} for n, x in v.items()} for k, v in now.items()}
    print("within-day done", flush=True)
    res["week_ahead"] = week_ahead(fr)
    am, noon = hourly_series(fr, runs[9]), hourly_series(fr, runs[12])
    yrs = PERIODS
    res["price_A"] = integrate.check_price(h, am, yrs)
    res["price_C"] = integrate.check_gap(h, am, 1000, yrs)
    res["price_D"] = integrate.check_range(integrate.range_table(h, noon), yrs)
    hh = pd.read_parquet(market.DATA / "half_hourly.parquet")
    hh = hh[(hh.index >= "2021-06-01") & (hh.index < h.index[-1])]
    N = {n: {c: pd.Series(x[c], h.index) for c in ("p", "op", "miss")} for n, x in now[2].items()}
    d = integrate.imbalance_table(hh, N)
    pick = {k: integrate.EXTRA[k] for k in ("base", "+ wind and demand parts")}
    res["price_B"] = {"tune": integrate.check_imbalance(d, .15, "2022-01-01", "2024-12-01", pick)}
    if "test" in PERIODS:
        res["price_B"]["test"] = integrate.check_imbalance(d, .15, "2025-01-01", end[:7] + "-01", pick)
    (RES / "backtest.json").write_text(json.dumps(res, indent=1, default=float))
    with open(market.DATA / "runs.pkl", "wb") as f:
        pickle.dump(dict(fr=fr, runs=runs, now=now, h=h, today=today), f)
    return res


def _expert(o, j, m):
    e = np.abs(o["experts"][..., j] - o["y"])
    m = m & o.get("sun", m) & np.isfinite(e) & np.isfinite(o["p"])
    return round(float(e[m].mean()), 1) if m.any() else None


def _now_score(x, t, a, b):
    m = (t.year >= a) & (t.year <= b) & np.isfinite(x["p"]) & np.isfinite(x["y"]) & np.isfinite(x["op"]) & np.isfinite(x["q"][:, 0])
    e, eo = np.abs(x["y"] - x["p"])[m], np.abs(x["y"] - x["op"])[m]
    i = lambda v: int(np.argmin(abs(model.QS - v)))
    g = pd.Series(eo - e, t[m]).groupby(t[m].date).mean()
    return {"mae": round(float(e.mean()), 1), "op_mae": round(float(eo.mean()), 1), "cut": round(float(1 - e.mean() / eo.mean()), 3), "t": round(t_stat(g), 1),
            "cover": {str(int(round((v - u) * 100))): round(float(((x["y"] >= x["q"][:, i(u)]) & (x["y"] <= x["q"][:, i(v)]))[m].mean()), 3) for u, v in ((.25, .75), (.1, .9), (.05, .95))}}


if __name__ == "__main__":
    import warnings
    warnings.filterwarnings("ignore")
    import study                                                                 # so that saved objects belong to `study`, not to __main__
    study.main(sys.argv[1] if len(sys.argv) > 1 else "2024-12-31")
