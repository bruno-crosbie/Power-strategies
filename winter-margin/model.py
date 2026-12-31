"""Parts of the margin and how each is forecast. Every function takes weather in the same form, so the same parts serve the forecast (ensemble) and the winter
simulation (ERA5).

Weather is a dict of arrays with the last two axes hours x places: wind, ewind (m/s at 100 m), temp, etemp, ftemp (deg C), solar (W/m2), and tmean, ftmean: mean
temperature of the 24 hours before.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.ndimage import gaussian_filter1d
from scipy.optimize import nnls

ROOT = Path(__file__).resolve().parent
OUT = Path(os.environ.get("WINTER_DATA", ROOT / "data"))
RAW = OUT / "raw"
UK, D = "Europe/London", pd.Timedelta(days=1)
HOURS = np.arange(6, 22)                                                      # local hours of the day that are modelled
SCOT = [0, 1, 2, 3, 4]                                                         # places in weather.WIND north of the network boundary
LEADS = np.arange(1, 15)

_g = np.arange(0, 45.01, .1)
_p = np.clip((_g ** 3 - 27) / (11.5 ** 3 - 27), 0, 1)
_p[(_g < 3) | (_g > 27)] = 0
_curve = gaussian_filter1d(_p, 13)


def power(v):
    return np.interp(v, _g, _curve).astype("f4")


def easter(y):
    a, b, c = y % 19, y // 100, y % 100
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    q = h + m - 7 * n + 114
    return pd.Timestamp(y, q // 31, q % 31 + 1)


_EASTER = {y: easter(y) for y in range(1940, 2040)}


def calendar(days):
    """Day features: weekday groups, holidays, season. days x k."""
    days = pd.DatetimeIndex(days)
    md = days.month * 100 + days.day
    e = pd.DatetimeIndex([_EASTER[y] for y in days.year])
    hol = md.isin([1225, 1226, 101]) | (days == e - 2 * D) | (days == e + D)
    xmas = ((md >= 1222) | (md <= 102)) & ~hol
    dow = days.dayofweek.values
    doy = (days.dayofyear.values + 184) % 366                                 # runs through the winter without a break
    s = (doy - 180) / 90.
    return np.column_stack([dow == 0, dow == 4, dow == 5, dow == 6, (dow == 2) | (dow == 3), hol & (dow < 5), xmas & (dow < 5), (md == 1225), s, s ** 2, s ** 3, s ** 4]).astype("f4")


def bst(days):
    """1 where the clock is one hour ahead of GMT."""
    t = pd.DatetimeIndex(days) + pd.Timedelta(hours=12)
    return (t.tz_localize(UK).tz_convert("UTC").tz_localize(None).hour == 11).astype(int) * 1


def holiday(days):
    c = calendar(days)
    return (c[:, 5] + c[:, 6] + c[:, 7]) > 0


# ---------------------------------------------------------------- wind
class Wind:
    """Output of the metered fleet before curtailment = capacity index x weighted site power. Weights by non-negative least squares."""

    def fit(self, w, y, cap):
        P = power(w["wind"]).reshape(-1, w["wind"].shape[-1])
        t = (y / cap[:, None]).reshape(-1)
        ok = np.isfinite(t) & np.isfinite(P).all(1)
        P1 = np.column_stack([P, np.full(len(P), .05)])
        self.w, _ = nnls(P1[ok].astype(float), t[ok])
        self.res = y - self.predict(w, cap)
        return self

    def predict(self, w, cap):
        P = power(w["wind"])
        cap = np.asarray(cap, dtype="f4").reshape((-1,) + (1,) * (P.ndim - 2))
        return np.clip(P @ self.w[:-1].astype("f4") + .05 * self.w[-1], 0, None) * cap


# ---------------------------------------------------------------- demand
def heat(t):
    return np.clip(15.5 - t, 0, None)


class Demand:
    """One ridge regression per hour on heating need today and yesterday, wind, sunshine (embedded panels), season and calendar."""

    def x(self, w, days):
        T, TM = w["temp"].mean(-1), w["tmean"].mean(-1)[..., None] * np.ones(w["temp"].shape[-2], "f4")
        P = power(w["wind"][..., [2, 3, 12, 13]]).mean(-1)
        S = w["solar"].mean(-1) / 100
        cols = [heat(T), heat(TM), np.clip(5 - T, 0, None), P, S, heat(T) * P]
        c = calendar(days)
        sh = T.shape
        cols += [np.broadcast_to(c[(slice(None),) + (None,) * (T.ndim - 1) + (k,)], sh) for k in range(c.shape[1])]
        return np.stack(cols, -1).astype("f4")

    def fit(self, w, days, y):
        X = self.x(w, days)
        self.m, self.s, self.b = [], [], []
        for h in range(X.shape[-2]):
            A, t = X[:, h], y[:, h]
            ok = np.isfinite(t) & np.isfinite(A).all(1)
            m, s = A[ok].mean(0), A[ok].std(0) + 1e-6
            Z = (A[ok] - m) / s
            t0 = t[ok].mean()
            b = np.linalg.solve(Z.T @ Z + 1. * np.eye(Z.shape[1]), Z.T @ (t[ok] - t0))
            self.m.append(m), self.s.append(s), self.b.append(np.r_[b, t0])
        self.m, self.s, self.b = np.array(self.m, "f4"), np.array(self.s, "f4"), np.array(self.b, "f4")
        self.res = y - self.predict(w, days)
        return self

    def predict(self, w, days):
        X = self.x(w, days)
        return (((X - self.m) / self.s) * self.b[:, :-1]).sum(-1) + self.b[:, -1]


# ---------------------------------------------------------------- imports
class Imports:
    """Net imports as a share of open cable capacity: regression on wind and cold on both sides, hour, weekend and the flows of the last week."""

    def x(self, w, days, demand, windpot, week, cap):
        n = demand.ndim
        d = lambda v: np.broadcast_to(np.asarray(v, "f4").reshape((-1,) + (1,) * (n - 1)), demand.shape)
        hr = lambda v: np.broadcast_to(np.asarray(week, "f4").reshape((week.shape[0],) + (1,) * (n - 2) + (week.shape[1],)), demand.shape)
        E, GB = power(w["ewind"]).mean(-1), windpot / 1e4
        FT, ET = heat(w["ftemp"]).mean(-1), heat(w["etemp"]).mean(-1)
        L = demand / 1e4
        h = np.broadcast_to(HOURS.astype("f4"), demand.shape)
        wk = d(pd.DatetimeIndex(days).dayofweek.values >= 5)
        res = L - GB
        return np.stack([GB, GB ** 2, E, E ** 2, FT / 10, ET / 10, L, res, np.clip(res - 2.5, 0, None), wk, np.sin(h / 24 * 2 * np.pi), np.cos(h / 24 * 2 * np.pi), np.sin(h / 12 * 2 * np.pi),
                         np.cos(h / 12 * 2 * np.pi), (h >= 16) & (h <= 19), GB * E, hr(week), d(cap / 1e4)], -1).astype("f4")

    def fit(self, X, y, lam=30.):
        A, t = X.reshape(-1, X.shape[-1]), y.reshape(-1)
        ok = np.isfinite(t) & np.isfinite(A).all(1)
        self.m, self.s, self.t0 = A[ok].mean(0), A[ok].std(0) + 1e-6, t[ok].mean()
        Z = (A[ok] - self.m) / self.s
        self.b = np.linalg.solve(Z.T @ Z + lam * np.eye(Z.shape[1]), Z.T @ (t[ok] - self.t0)).astype("f4")
        return self

    def predict(self, X):
        return np.clip(((X - self.m) / self.s) @ self.b + self.t0, -1, 1)


# ---------------------------------------------------------------- network
class Network:
    """Generation locked in the north: looked up among recent hours with similar wind in Scotland, so it follows the limits in force."""

    def __init__(self, scot, off):
        ok = np.isfinite(scot) & np.isfinite(off)
        o = np.argsort(scot[ok])
        self.x, self.y = scot[ok][o], off[ok][o]

    def draw(self, x, rng, k=30):
        if len(self.x) < 60:
            return np.zeros_like(x)
        i = np.searchsorted(self.x, x) + rng.integers(-k // 2, k // 2 + 1, x.shape[:-1] + (1,))      # one shift per day keeps the hours together
        return self.y[np.clip(i, 0, len(self.x) - 1)]


# ---------------------------------------------------------------- stations
class Units:
    """Declared limit in the peak against the availability announced L days before. Shares are drawn per unit from past cases of the same kind, lead group
    and state (running or out this morning)."""
    GROUP = {1: 0, 2: 0, 3: 1, 4: 1, 5: 2, 6: 2, 7: 2, 8: 3, 9: 3, 10: 3, 11: 4, 12: 4, 13: 4, 14: 4}

    def fit(self, t):
        """t: rows kind, lead, up (state), av (announced), cap, mel"""
        self.q = {}
        t = t.assign(g=t.lead.map(self.GROUP), on=t.av > .1 * t.cap)
        for k, x in t.groupby(["kind", "g", "up", "on"]):
            r = (x.mel / x.av).clip(0, 1.3) if k[3] else (x.mel / x.cap).clip(0, 1.1)
            r = r[np.isfinite(r)].values
            if len(r) >= 40:
                self.q[k] = np.quantile(r, np.linspace(0, 1, 201))
        return self

    def draw(self, kind, lead, up, av, cap, n, rng):
        """n draws of the total for one day. Arrays over units."""
        tot, g = np.zeros(n, "f4"), self.GROUP[int(lead)]
        on = av > .1 * cap
        for k in np.unique(kind):
            for a in (True, False):
                for b in (True, False):
                    m = (kind == k) & (up == a) & (on == b)
                    if not m.any():
                        continue
                    q = self.q.get((k, g, a, b))
                    if q is None:
                        q = self.q.get((k, g, True, b), np.r_[np.ones(200), 1.] if b else np.zeros(201))
                    r = q[rng.integers(0, 201, (n, m.sum()))]
                    tot += (r * (av[m] if b else cap[m])).sum(1)
        return tot
