"""Compass: market maker of the multi-product contest.

Price view   mean of two forecasts of each delivery day, both relative to the mean price of the last seven known days
               1. ridge regressions per group of days ahead, fitted to absolute rather than squared errors, with bank holidays
               2. plain ridge regressions plus small boosted trees on what they leave over, for the next seven days
Quoting      one moved week-ahead price for the week and its options, so they always agree. Every trade moves the price against
             the taker, most of the move is kept for the next hours, and the position held shifts the price as well.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from curve import GROUPS, PLANT, inputs
from engine2 import Maker
from options import price

D = pd.Timedelta


def easter(y):
    a = y % 19; b, c = divmod(y, 100); e, f = divmod(b, 4); g = (8 * b + 13) // 25; h = (19 * a + b - e - g + 15) % 30; i, k = divmod(c, 4)
    l = (32 + 2 * f + 2 * i - h - k) % 7; m = (a + 11 * h + 22 * l) // 451; n = h + l - 7 * m + 114; return pd.Timestamp(y, n // 31, n % 31 + 1)


def holidays(first=2021, last=2032):
    s = set()
    for y in range(first, last):
        mon = lambda m: [x for x in pd.date_range(f"{y}-{m:02d}-01", periods=31) if x.dayofweek == 0 and x.month == m]
        s |= {easter(y) - D(days=2), easter(y) + D(days=1), mon(5)[0], mon(5)[-1], mon(8)[-1], *(pd.Timestamp(y, *x) for x in ((1, 1), (12, 25), (12, 26)))}
    return s


HOLIDAYS = holidays()


def features(d, c, trees=False):
    x, level = inputs(d, c); x = x.copy(); day = d.day.astype("datetime64[ns]")
    x["hol"] = (day.isin(HOLIDAYS) & (day.dt.dayofweek < 5)).astype(float)
    x["xmas"] = (((day.dt.month == 12) & (day.dt.day >= 23)) | ((day.dt.month == 1) & (day.dt.day <= 2))).astype(float)
    if trees: x["resid"] = d.demand - d.wind.fillna(d.wind_7); x["wind_abs"] = d.wind.fillna(d.wind_7); x["wind_yr"] = (d.wind - d.wind_7).fillna(0) * d.yr_cos
    return x, level


class Ridge:
    def __init__(self, robust=None, near=300.0, far=1000.0): self.robust, self.near, self.far = robust, near, far

    def _z(self, x, mu, sd): return np.c_[np.ones(len(x)), np.clip(np.nan_to_num((x.to_numpy(float) - mu) / sd), -3, 3)]

    def fit(self, past):
        self.m = {}
        for c in ("base", "peak"):
            q = past[past[c].notna() & ((past.day.dt.dayofweek < 5) | (c == "base"))]; x, level = features(q, c); a = q.ahead.to_numpy()
            y = np.clip((q[c] - q[c + "_7"]).to_numpy() / level, -1.2, 1.2)
            for lo, hi in GROUPS:
                k = (a >= lo - (lo > 4)) & (a <= hi + (lo > 4)); X = x[k].to_numpy(float); X[:, np.isnan(X).all(0)] = 0.0; mu, sd = np.nanmean(X, 0), np.nanstd(X, 0) + 1e-9; Z = self._z(x[k], mu, sd)
                pen = (self.near if hi <= 4 else self.far) * k.sum() / 1000 * np.eye(Z.shape[1]); pen[0, 0] = 0; w = np.ones(k.sum())
                for _ in range(6 if self.robust else 1):            # reweighting: errors above `robust` count by size, not by square
                    A = Z * w[:, None]; b = np.linalg.solve(A.T @ Z + pen, A.T @ y[k])
                    if self.robust: w = self.robust / np.maximum(np.abs(y[k] - Z @ b), self.robust)
                self.m[c, lo] = mu, sd, b
        return self

    def predict(self, d):
        out = pd.DataFrame(index=d.index, columns=["base", "peak"], dtype=float); a = d.ahead.to_numpy()
        for c in out:
            x, level = features(d, c); p = np.zeros(len(d))
            for lo, hi in GROUPS:
                k = (a >= lo) & (a <= hi); mu, sd, b = self.m[c, lo]
                if k.any(): p[k] = self._z(x[k], mu, sd) @ b
            ref = d[c + "_7"].to_numpy(); own = np.where(a > 10, 0.5, 1.0); out[c] = own * (ref + level * p) + (1 - own) * (0.7 * ref + 0.3 * d[c + "_28"].to_numpy())
        return out


class CompassMaker(Maker):
    name = "Compass"
    PARAMS = dict(half=0.03, step=0.025, size=(1, 2, 3), react=0.02, keep=0.92, skew=0.01, vreact=0.01)

    def __init__(self, **p): self.p = {**self.PARAMS, **p}

    # ---- price view
    def fit(self, past):
        past = past[past.hour.isin([8, 13])]                           # the live history keeps these two hours
        self.robust, self.plain = Ridge(robust=0.08).fit(past), Ridge().fit(past); f = self.plain.predict(past); self.trees = {}
        for c in ("base", "peak"):
            q = past[past[c].notna()]; x, level = features(q, c, True); y = np.clip((q[c] - f.loc[q.index, c]).to_numpy() / level, -0.6, 0.6); a = q.ahead.to_numpy()
            for lo, hi in GROUPS[:4]:
                k = (a >= lo) & (a <= hi); self.trees[c, lo] = HistGradientBoostingRegressor(max_iter=60, learning_rate=0.04, max_leaf_nodes=6, min_samples_leaf=max(20, int(k.sum() / 40)), max_features=0.4, l2_regularization=30, random_state=0).fit(x[k], y[k])

    def predict(self, X):
        a, b = self.robust.predict(X), self.plain.predict(X); h = X.ahead.to_numpy()
        for c in ("base", "peak"):
            x, level = features(X, c, True); z = np.zeros(len(X))
            for lo, hi in GROUPS[:4]:
                k = (h >= lo) & (h <= hi)
                if k.any(): z[k] = self.trees[c, lo].predict(x[k]) * level[k]
            b[c] += z
        return (a + b) / 2

    # ---- quoting
    def reset(self): self.carry, self.vol, self.held = {}, {}, {}

    def new_hour(self):
        for x in (self.carry, self.vol):
            for c in x: x[c] *= self.p["keep"]

    def shift(self, week): return self.carry.get(week, 0.0) - self.p["skew"] * sum(self.held.get(week, {}).values())

    def quote(self, q):
        p = self.p; week = q.week if q.kind else q.contract; self.held.setdefault(week, {})
        if q.kind:
            self.held[week][q.contract] = price(q.forward, q.strike, q.sd, q.kind)[1] * q.position / q.lot
            F, sd = q.forward + q.unc * self.shift(week), q.sd * max(0.5, 1 + self.vol.get(week, 0.0)); mid, d = price(F, q.strike, sd, q.kind); wide = 0.4 + 0.6 * abs(d)
        else: self.held[week][q.contract] = q.position / q.lot; mid = q.forecast + q.unc * self.shift(week); wide = 1.0
        L = [(wide * q.unc * (p["half"] + i * p["step"]), s * q.lot) for i, s in enumerate(p["size"])]; return [(mid - x, s) for x, s in L], [(mid + x, s) for x, s in L]

    def on_trade(self, q, side, mw):
        week = q.week if q.kind else q.contract; d = price(q.forward, q.strike, q.sd, q.kind)[1] if q.kind else 1.0
        self.carry[week] = self.carry.get(week, 0.0) + side * d * self.p["react"] * mw / q.lot
        if q.kind: self.vol[week] = self.vol.get(week, 0.0) + side * self.p["vreact"] * mw / q.lot
