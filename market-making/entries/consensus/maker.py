"""Consensus market maker: fair price is the average of five models; quotes at the widest gap allowed and learns from trades.

Three ridge regressions (different inputs and history lengths) and two boosted-tree models are refitted every month. Their
errors differ, so the average beat each of them in both 2022 and 2023. After a trade both quotes move: by little after a
single trade, which may be a customer, and by more when a second trade follows in the same direction.
All settings were chosen on 2022-23 only, against seven test traders.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from dataset import FEATURES
from players import Maker

LINEAR = ["mid_last", "mid_mean24", "mid_d1", "mid_d7", "sip_last", "spread_2h", "spread_24h", "niv_last", "niv_2h", "niv_24h",
          "wind_fc", "wind_rev", "wind_ramp", "demand_fc", "demand_ramp", "outage", "outage_new", "sp_sin", "sp_cos", "weekend"]
EXTRA = ["res_ramp", "gap_pub", "sm", "res2", "wp", "nivp", "tight", "s2", "c2", "s3", "c3"]
TREES = list(FEATURES)
TREES_WIDE = TREES + ["res", "res_ramp", "gap_d1", "gap_pub", "sm"]


def add_inputs(x: pd.DataFrame) -> pd.DataFrame:
    y = x.copy()
    y["res"] = x.demand_fc - x.wind_fc; y["res_ramp"] = x.demand_ramp - x.wind_ramp         # demand left after wind, GW
    y["gap_d1"] = x.mid_d1 - x.mid_last; y["gap_pub"] = x.public - x.mid_last; y["sm"] = x.sip_last - x.mid_last
    y["res2"] = (y.res - 18).clip(0) ** 2 / 50; y["tight"] = y.res * x.mid_mean24 / 1000
    y["wp"] = x.wind_rev * x.mid_mean24 / 100; y["nivp"] = x.niv_last * x.mid_mean24 / 1e4
    a = np.arctan2(x.sp_sin, x.sp_cos)
    for h in (2, 3): y[f"s{h}"] = np.sin(h * a); y[f"c{h}"] = np.cos(h * a)
    return y


def recent(d, days): return d[d.start >= d.start.max() - pd.Timedelta(days=days)]


class LeadRidge:
    """One ridge regression per lead on inputs clipped at three standard deviations; target clipped at £150/MWh."""
    def __init__(self, inputs, alpha, days): self.inputs, self.alpha, self.days = inputs, alpha, days
    def _x(self, d): return np.clip(np.nan_to_num((d[self.inputs].to_numpy(float) - self.mu) / self.sd), -3, 3)

    def fit(self, d):
        d = recent(d, self.days); self.mu = d[self.inputs].mean().to_numpy(); self.sd = d[self.inputs].std().to_numpy() + 1e-9; self.w = {}
        for lead, e in d.groupby("lead"):
            X = np.c_[np.ones(len(e)), self._x(e)]; pen = self.alpha * np.eye(X.shape[1]); pen[0, 0] = 0
            self.w[lead] = np.linalg.solve(X.T @ X + pen, X.T @ np.clip((e.sip - e.mid_last).to_numpy(), -150, 150))

    def predict(self, X):
        W = np.array([self.w[k] for k in X.lead]); return X.mid_last.to_numpy() + W[:, 0] + (W[:, 1:] * self._x(X)).sum(1)


class Trees:
    """Boosted trees. With `scaled` the target is a fraction of the average price, so 2022 levels do not dominate."""
    def __init__(self, inputs, scaled, **k): self.inputs, self.scaled, self.k = inputs, scaled, k
    def _s(self, d): return d.mid_mean24.clip(30).fillna(30).to_numpy() if self.scaled else np.ones(len(d))

    def fit(self, d):
        d = recent(d, 365); c = 1.2 if self.scaled else 150
        y = np.clip((d.sip - d.mid_last).to_numpy() / self._s(d), -c, c)
        self.m = HistGradientBoostingRegressor(learning_rate=0.06, random_state=0, **self.k).fit(d[self.inputs], y)

    def predict(self, X): return X.mid_last.to_numpy() + self.m.predict(X[self.inputs]) * self._s(X)


class ConsensusMaker(Maker):
    name = "Consensus market maker"
    # half: £/MWh from mid-price to quote; first, more: move after the first and each further trade in the same direction;
    # keep: share carried to the next half-hour; spill: share passed to each neighbouring slot; skew, near: £/MWh per MW
    # held in the slot and in the three slots either side
    PARAMS = dict(half=6.0, first=1.0, more=4.0, keep=0.2, spill=0.4, skew=0.15, near=0.02)

    def __init__(self, **params):
        self.p = {**self.PARAMS, **params}
        self.models = [LeadRidge(LINEAR, 300.0, 365), LeadRidge(LINEAR, 300.0, 200), LeadRidge(LINEAR + EXTRA, 1000.0, 365),
                       Trees(TREES, False, max_iter=120, max_leaf_nodes=15, min_samples_leaf=400),
                       Trees(TREES_WIDE, True, max_iter=150, max_leaf_nodes=8, min_samples_leaf=1000)]

    def fit(self, past):
        d = add_inputs(past[past.sip.notna() & past.mid_last.notna()])
        for m in self.models: m.fit(d)

    def predict(self, X):
        x = add_inputs(X); return np.mean([m.predict(x) for m in self.models], axis=0)

    def new_day(self, n_slots):
        self.carry = [0.0] * n_slots; self.held = [0.0] * n_slots; self.last = (None, 0)

    def new_half_hour(self, first, last):
        for s in range(first, last + 1): self.carry[s] *= self.p["keep"]
        self.last = (None, 0)

    def quote(self, q):
        p, s, H = self.p, q.slot, self.held; near = 0.0
        for j in (1, 2, 3):
            if s + j < len(H): near += 0.5 ** (j - 1) * H[s + j]
            if s - j >= 0: near += 0.5 ** (j - 1) * H[s - j]
        c = q.forecast + self.carry[s] - p["skew"] * q.position - p["near"] * near
        return c - p["half"], c + p["half"]

    def on_trade(self, slot, side, first, last):
        p = self.p; repeat = self.last == (slot, side); self.last = (slot, side); self.held[slot] -= 5 * side
        g = side * (p["more"] if repeat else p["first"]); self.carry[slot] += g
        for j in (1, 2, 3):
            g *= p["spill"]
            if slot + j <= last: self.carry[slot + j] += g
            if slot - j >= first: self.carry[slot - j] += g
