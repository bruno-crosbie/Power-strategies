"""Ensemble trader: mean of five ridge price curves, and patient orders when the quote is far enough from that view.

Each curve forecasts a delivery day's N2EX price minus the mean of the last seven known days, divided by the 28-day price level.
Models are grouped by the number of days since the last known price, not by calendar days ahead, because the auction at 10:00
changes what is known within a day. The five curves differ in inputs, regularisation and how strongly spikes are clipped.
All settings were chosen on 2022-23 only.
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

from engine2 import Trader

GROUPS = [(1, 1), (2, 2), (3, 3), (4, 5), (6, 7), (8, 10), (11, 14), (15, 21)]     # days since the last known price
PLANT = ["demand", "margin", "nuclear", "gas", "links"]
CALENDAR = ["sat", "sun", "mon", "fri", "yr_sin", "yr_cos"]
# near, far: ridge penalty up to and beyond three days; clip: largest move used in the fit, share of the price level
CURVES = [dict(near=100.0, far=300.0, clip=1.2, shape=True, scarcity=False),
          dict(near=300.0, far=1000.0, clip=0.6, shape=True, scarcity=True),
          dict(near=300.0, far=1000.0, clip=0.6, shape=False, scarcity=False),
          dict(near=100.0, far=1000.0, clip=0.8, shape=True, scarcity=False),
          dict(near=100.0, far=300.0, clip=1.2, shape=False, scarcity=False)]


def since(d): return (d.day - d.last_day).dt.days.to_numpy()


def inputs(d: pd.DataFrame, c: str, shape: bool, scarcity: bool):
    level = d[c + "_28"].clip(lower=40).to_numpy(float); ref = d[c + "_7"]; x = pd.DataFrame(index=d.index)
    for n, v in (("last", d[c + "_last"] - ref), ("m28", d[c + "_28"] - ref), ("dow", d[c + "_dow"] - ref), ("mid", d.mid_24 - d.da_24),
                 ("mid4", d.mid_4 - d.da_4), ("sip", d.sip_24 - d.da_24), ("mid_level", d.mid_24 - ref)): x[n] = v / level
    for k in PLANT: x[k] = d[k] - d[k + "_7"]
    x["wind"] = (d.wind - d.wind_7).fillna(0.0); x["wind_next"] = d.wind_next - d.wind_7
    x["wind_7"], x["margin_7"], x["margin_abs"] = d.wind_7, d.margin_7, d.margin
    for k in CALENDAR: x[k] = d[k]
    x["since"] = since(d)
    if scarcity:                                         # little spare plant, little wind, high demand after wind
        wind = d.wind.fillna(d.wind_next); load = d.demand - wind
        x["tight"] = np.clip(8 - d.margin, 0, 8) ** 2 / 8; x["load"] = load - d.demand_7 + d.wind_7
        x["calm"] = np.clip(6 - wind, 0, 6); x["load2"] = np.clip(load - 30, 0, 30) ** 2 / 50
    if shape:                                            # peak against base
        for n, k in (("peak_7", "_7"), ("peak_last", "_last"), ("peak_dow", "_dow")): x[n] = (d["peak" + k] - d["base" + k]) / level
    return x.to_numpy(float), level


class RidgeCurve:
    def __init__(self, near, far, clip, shape, scarcity): self.near, self.far, self.clip, self.kind = near, far, clip, (shape, scarcity)

    @staticmethod
    def _z(x, mu, sd): return np.c_[np.ones(len(x)), np.clip(np.nan_to_num((x - mu) / sd), -3, 3)]

    def fit(self, past):
        self.m = {}
        for c in ("base", "peak"):
            d = past[past[c].notna()]; x, level = inputs(d, c, *self.kind); s = since(d)
            y = np.clip((d[c] - d[c + "_7"]).to_numpy(float) / level, -self.clip, self.clip)
            for lo, hi in GROUPS:
                k = (s >= lo - (lo > 3)) & (s <= hi + (lo > 3))
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", RuntimeWarning); mu, sd = np.nanmean(x[k], 0), np.nanstd(x[k], 0) + 1e-9
                Z = self._z(x[k], mu, sd); pen = (self.near if hi <= 3 else self.far) * k.sum() / 1000 * np.eye(Z.shape[1]); pen[0, 0] = 0
                self.m[c, lo] = mu, sd, np.linalg.solve(Z.T @ Z + pen, Z.T @ y[k])
        return self

    def predict(self, d, c):
        x, level = inputs(d, c, *self.kind); s = since(d); p = np.full(len(d), np.nan)
        for lo, hi in GROUPS:
            k = (s >= lo) & (s <= hi)
            if k.any(): mu, sd, b = self.m[c, lo]; p[k] = self._z(x[k], mu, sd) @ b
        week, month = d[c + "_7"].to_numpy(float), d[c + "_28"].to_numpy(float); own = np.where(s > 10, 0.5, 1.0)
        return own * (week + level * p) + (1 - own) * (0.7 * week + 0.3 * month)


class EnsembleTrader(Trader):
    name = "Ensemble trader"
    # trust, option_trust: weight on its own view against the quote; theta, option_theta: gain needed, in units of unc; patience: extra gain
    # needed while many quotes are left; close: gain needed to close a position; share: largest part of equity tied up as deposits
    PARAMS = dict(trust=0.6, option_trust=0.5, theta=0.03, option_theta=0.05, patience=0.05, close=0.03, share=0.7)

    def __init__(self, **p): self.p = {**self.PARAMS, **p}; self.reset()
    def fit(self, past): self.curves = [RidgeCurve(**k).fit(past) for k in CURVES]
    def predict(self, X): return pd.DataFrame({c: np.mean([m.predict(X, c) for m in self.curves], axis=0) for c in ("base", "peak")}, index=X.index)
    def reset(self): self.anchor = {}

    def act(self, q):
        if not q.bids or not q.offers: return 0
        p = self.p; mid = (q.bids[0][0] + q.offers[0][0]) / 2
        # the first quote of the hour carries the market maker's opinion; later moves in the hour come from own trades
        if self.anchor.get(q.contract, (None,))[0] != q.left: self.anchor[q.contract] = (q.left, mid)
        t = p["option_trust"] if q.kind else p["trust"]; view = t * q.forecast + (1 - t) * self.anchor[q.contract][1]
        need = (p["option_theta"] if q.kind else p["theta"]) + p["patience"] * min(q.left, 20) / 20
        for side, levels in ((1, q.offers), (-1, q.bids)):
            closing = side * q.position < 0; limit = p["close"] if closing else need; mw = 0.0
            for price, size in levels:
                if side * (view - price) / q.unc <= limit: break
                mw += size
            if mw <= 0: continue
            if closing: return side * min(mw, abs(q.position))
            return side * mw if q.free >= (1 - p["share"]) * q.equity else 0
        return 0
