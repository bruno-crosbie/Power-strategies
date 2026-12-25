"""Does river heat predict French nuclear cuts a few days ahead, and is that already in GB prices?

Summers only (Jun to Sep). 2016-2022 fits, 2023-2024 validates, 2025-2026 is the hold-out, scored once.
Decision day D uses output and weather up to D-1.
"""
import json
import sys

import numpy as np
import pandas as pd

from data import DATA

SPLIT = {"fit": (2016, 2022), "validate": (2023, 2024), "holdout": (2025, 2026)}
HORIZONS = (1, 2, 3, 5)
out = {}


def frame():
    n, w = pd.read_pickle(DATA / "nuclear.pkl"), pd.read_pickle(DATA / "weather.pkl")
    d = pd.DataFrame(index=pd.date_range("2016-01-01", n.index.max()))
    for r in ("rhone", "garonne"):
        d[r] = n[r]
    d["river"] = d.rhone + d.garonne
    y = d.river.shift(1)                                              # latest evening known on day D
    d["level_gap"] = y - d.river.shift(1).rolling(30, min_periods=15).mean()
    d["change"] = y - d.river.shift(4)
    for r in ("rhone", "garonne"):
        t = w[f"t_{r}"].reindex(d.index)
        d[f"heat_{r}"] = (t.shift(1).rolling(7).mean() - 22).clip(lower=0)      # a hot week warms the river
        d[f"warming_{r}"] = t.shift(1).rolling(3).mean() - t.shift(4).rolling(3).mean()
        d[f"next_{r}"] = (t[::-1].rolling(4).mean()[::-1] - 22).clip(lower=0)   # weather on D to D+3, seen with hindsight
    d["low_flow"] = (250 - w.q_garonne.reindex(d.index).shift(1)).clip(lower=0) / 100
    for h in HORIZONS:
        d[f"y{h}"] = d.river.shift(-h) - y
    return d[d.index.month.isin([6, 7, 8, 9])]


BASE = ["level_gap", "change"]
HEAT = BASE + ["heat_rhone", "heat_garonne", "warming_rhone", "warming_garonne", "low_flow"]
BEST = HEAT + ["next_rhone", "next_garonne"]


def fit(d, cols, target):
    q = d[(d.index.year <= 2022)].dropna(subset=cols + [target])
    x = np.column_stack([np.ones(len(q)), q[cols]])
    return np.linalg.lstsq(x, q[target], rcond=None)[0]


def pred(d, cols, b):
    return pd.Series(np.column_stack([np.ones(len(d)), d[cols]]) @ b, d.index)


def hac_t(g, lags=5):
    g = g.dropna().to_numpy(); u = g - g.mean(); v = u @ u
    for l in range(1, lags + 1):
        v += 2 * (1 - l / (lags + 1)) * (u[l:] @ u[:-l])
    return round(float(g.mean() / np.sqrt(v) * len(g)), 2)


def years(d, part):
    a, b = SPLIT[part]; return d[(d.index.year >= a) & (d.index.year <= b)]


def forecast(part, d):
    rows = []
    for h in HORIZONS:
        q = years(d, part).dropna(subset=BEST + [f"y{h}"]); y = q[f"y{h}"]; e = {"no change": y.abs()}
        for n, c in (("recent output", BASE), ("+ heat and flow", HEAT), ("+ actual weather to D+3", BEST)):
            e[n] = (y - pred(q, c, fit(d, c, f"y{h}"))).abs()
        g = e["recent output"] - e["+ heat and flow"]
        hot = q.heat_rhone + q.heat_garonne > 2
        rows.append({"days_ahead": h, "n": len(q), **{k: round(v.mean()) for k, v in e.items()}, "heat_gain_mw": round(g.mean(), 1), "t": hac_t(g),
                     "hot_days": int(hot.sum()), "hot_gain_mw": round(g[hot].mean(), 1) if hot.any() else None})
    return pd.DataFrame(rows)


def reg(y, x):
    q = pd.concat([y, x], axis=1).dropna(); Y = q.iloc[:, 0].to_numpy(); X = np.column_stack([np.ones(len(q)), q.iloc[:, 1:]])
    b = np.linalg.lstsq(X, Y, rcond=None)[0]; u = X * (Y - X @ b)[:, None]; s = u.T @ u
    for l in range(1, 6):
        g = u[l:].T @ u[:-l]; s += (1 - l / 6) * (g + g.T)
    i = np.linalg.inv(X.T @ X); return len(q), round(b[1], 2), round(b[1] / np.sqrt((i @ s @ i)[1, 1]), 2)


def price(part, d):
    p = pd.read_pickle(DATA / "prices.pkl"); full = p.reindex(pd.date_range(p.index.min(), p.index.max()))
    q = d.join(pd.DataFrame({"gap1": (full.mid - full.da).shift(-1), "da_move": full.da.shift(-3) - full.da, "base": full.da})).dropna(subset=HEAT + ["gap1"])
    q["signal"] = pred(q, HEAT, fit(d, HEAT, "y1")) / 1e3              # predicted change in GW, for D+1
    q["actual"] = q.y1 / 1e3
    q = years(q, part) if part != "fit" else q[q.index.year == 2022]
    r = {}
    for n, y, x in (("tomorrow's within-day minus day-ahead, per GW predicted", "gap1", "signal"),
                    ("tomorrow's within-day minus day-ahead, per GW actual change", "gap1", "actual"),
                    ("day-ahead price move over 3 days, per GW predicted", "da_move", "signal")):
        k, b, t = reg(q[y], q[[x]]); r[n] = {"days": k, "gbp": b, "t": t}
    heat = q.heat_rhone + q.heat_garonne
    k, b, t = reg(q.gap1, heat.rename("h")); r["tomorrow's within-day minus day-ahead, per degree of heat"] = {"days": k, "gbp": b, "t": t}
    cut = q.signal < -0.3; pnl = q.gap1[cut] - 1.0                      # buy day-ahead, sell within-day, GBP1 cost
    r["buy when a cut of 0.3 GW or more is predicted"] = {"days": int(cut.sum()), "gbp": round(pnl.mean(), 2), "t": round(pnl.mean() / pnl.std() * len(pnl) ** .5, 2) if cut.sum() > 5 else None}
    return r


if __name__ == "__main__":
    d = frame()
    for part in (["holdout"] if "holdout" in sys.argv else ["fit", "validate"]):
        f = forecast(part, d); pr = price(part, d)
        print("\n", part); print(f.to_string(index=False)); print(json.dumps(pr, indent=1))
        json.dump({"forecast_mw": f.to_dict("records"), "prices": pr}, open(f"results/{part}.json", "w"), indent=1, default=float)
