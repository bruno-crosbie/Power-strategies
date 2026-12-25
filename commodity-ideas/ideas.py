"""Signals for ideas 1 to 4. Every signal at day t uses prices to t and weather to t-1."""
import itertools
import os
import numpy as np
import pandas as pd
from engine import load

WX = os.environ.get("WEATHER_PKL", "/tmp/w/wx.pkl")
_w = {}


def weather():
    if not _w:
        _w["d"] = pd.read_pickle(WX).sort_index()
    return _w["d"]


def seasonal_z(x, min_years=8):
    """Compare with the same time of year (within 15 days) in earlier years only."""
    out = pd.Series(np.nan, index=x.index)
    v, doy, yr = x.values, x.index.dayofyear.values, x.index.year.values
    # Yearly mean and mean square around each calendar day.
    for d in range(1, 367):
        gap = np.abs(doy - d)
        near = (np.minimum(gap, 365 - gap) <= 15) & ~np.isnan(v)
        g = pd.DataFrame(dict(y=yr[near], v=v[near], q=v[near] ** 2)).groupby("y").agg(v=("v", "mean"), q=("q", "mean"), n=("v", "size"))
        g = g[g.n >= 20]
        for i in np.where(doy == d)[0]:
            p = g[g.index < yr[i] - (1 if d <= 15 else 0)]
            if len(p) >= min_years:
                m = p.v.mean()
                s = np.sqrt(max(p.q.mean() - m * m, 1e-12))
                out.iloc[i] = (v[i] - m) / s
    return out


def clip(z):
    return z.clip(-2, 2) / 2


def months(sig, ok):
    return sig.where(sig.index.month.isin(ok), 0.0)


# 1. Feedlot storms
FEED = ["USW00013985", "USW00023064", "USW00023047", "USW00024023", "USW00014935", "USW00014941"]


def cattle_index(kind):
    if ("c", kind) in _w:
        return _w[("c", kind)]
    w, cols = weather(), []
    for s in FEED:
        t = (w[(s, "TMAX")] + w[(s, "TMIN")]) / 20
        if kind == "cold":
            k = (w[(s, "AWND")] / 10 * 3.6).clip(lower=5) ** 0.16
            chill = 13.12 + 0.6215 * t - 11.37 * k + 0.3965 * t * k
            cols.append((-5 - chill).clip(lower=0))
        else:
            cols.append((w[(s, "PRCP")] / 10).where((t > -5) & (t < 8), 0.0).where(t.notna()))
    _w[("c", kind)] = pd.concat(cols, axis=1).mean(axis=1)
    return _w[("c", kind)]


def cattle(kind, window, hedge):
    key = ("cz", kind, window)
    if key not in _w:
        _w[key] = seasonal_z(cattle_index(kind)["1980":"2024-04"].rolling(window, min_periods=int(window * .9)).mean())
    sig = months(clip(_w[key].shift(1)), [11, 12, 1, 2, 3, 4])
    return sig, ({"LIVECOW": 1, "FEEDCOW": -1} if hedge else {"LIVECOW": 1})


# 2. Petrol pulls corn. Dollars per bushel: 2.8 gallons at 80% of petrol, less corn net of by-products, less gas.
def corn(kind, hedge):
    idx = load("CORN").index
    rb, hh = load("GASOILINE").px.reindex(idx).ffill(limit=5), load("GAS_US").px.reindex(idx).ffill(limit=5)
    m = 2.8 * .8 * rb - .7 * load("CORN").px / 100 - .078 * hh
    how, n = kind
    if how == "level":
        z = (m - m.rolling(n).mean()) / m.rolling(n).std()
    else:
        c = m.diff(n)
        z = c / c.rolling(500, min_periods=250).std()
    return clip(z), ({"CORN": 1, hedge: -1} if hedge else {"CORN": 1})


# 3. Brazil's sugar or fuel switch
def sugar(kind, fuel, n):
    idx = load("SUGAR11").index
    lvl = lambda s: np.log1p(load(s).ret.fillna(0)).cumsum().reindex(idx, method="ffill")
    move = lvl(fuel).diff(n) - lvl("BRE").diff(n)
    if kind == "gap":
        move = move - (lvl("SUGAR11").diff(n) - lvl("BRE").diff(n))
    z = move / move.rolling(500, min_periods=250).std()
    return months(clip(z), range(4, 12)), {"SUGAR11": 1}


# 4. Cold on one side of the Atlantic
US = ["USW00094728", "USW00014739", "USW00013739", "USW00014771"]
EU = ["NLM00006260", "GM000010147", "NLE00152485", "GM000003319"]


def rel_cold(window):
    if ("r", window) not in _w:
        w = weather()["1975":"2024-04"]
        hdd = lambda ss: pd.concat([(18 - (w[(s, "TMAX")] + w[(s, "TMIN")]) / 20).clip(lower=0) for s in ss], axis=1).mean(axis=1)
        _w[("r", window)] = seasonal_z(hdd(US).rolling(window).mean()) - seasonal_z(hdd(EU).rolling(window).mean())
    return _w[("r", window)]


def diesel(window, lag, gate):
    cold = clip(rel_cold(window).shift(1 + lag) / 2 ** .5)
    if gate:
        idx = load("HEATOIL").index.intersection(load("GASOIL").index)
        gap = (load("HEATOIL").ret.reindex(idx) - load("GASOIL").ret.reindex(idx)).rolling(20).sum()
        cold = cold.reindex(idx)
        cold = cold.where(np.sign(gap) == np.sign(cold), 0.0)
    return months(-cold, [10, 11, 12, 1, 2, 3]), {"HEATOIL": 1, "GASOIL": -1}


IDEAS = {
    "cattle": (cattle, list(itertools.product(["cold", "mud"], [20, 40, 60], [False, True])), "1990-01-01"),
    "corn": (corn, list(itertools.product([("level", 250), ("level", 500), ("change", 20), ("change", 60)], [None, "SOYBEAN", "WHEAT"])), "2006-01-01"),
    "sugar": (sugar, list(itertools.product(["gap", "oil"], ["CRUDE_W", "GASOILINE"], [20, 40, 65])), "2003-01-01"),
    "diesel": (diesel, list(itertools.product([10, 20], [0, 7, 14], [False, True])), "1990-01-01"),
}
