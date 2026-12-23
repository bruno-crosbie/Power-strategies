"""Challenger: prices the within-day market move and the imbalance premium separately, then trades on the blend with the quote.

View = last published within-day price
     + expected move of the within-day price to delivery   (mean of three boosted-tree models; most of the signal)
     + expected imbalance price minus within-day price     (ridge regression per lead, target clipped; small, noisy signal)
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from dataset import FEATURES
from players import Trader

BASE = list(FEATURES)
LINEAR = [c for c in BASE if c != "lead"]


def inputs(X: pd.DataFrame) -> pd.DataFrame:
    """Published state plus differences and calendar terms, all from the row itself."""
    E = X[BASE].astype(float); loc = X.start.dt.tz_convert("Europe/London")
    last = loc - pd.to_timedelta(30 * (X.lead.astype(int) + 2), unit="min")
    for name, a, b in (("d1_gap", "mid_d1", "mid_last"), ("d7_gap", "mid_d7", "mid_last"), ("sip_gap", "sip_last", "mid_last"),
                       ("m24_gap", "mid_mean24", "mid_last"), ("resid", "demand_fc", "wind_fc"), ("resid_ramp", "demand_ramp", "wind_ramp"),
                       ("niv_ch", "niv_last", "niv_2h"), ("spr_ch", "spread_2h", "spread_24h"), ("d1_d7", "mid_d1", "mid_d7"),
                       ("d1_m24", "mid_d1", "mid_mean24")):
        E[name] = X[a].astype(float) - X[b].astype(float)
    E["wind_share"] = X.wind_fc / X.demand_fc
    E["dow"] = loc.dt.dayofweek.astype(float); E["yday"] = np.cos(2 * np.pi * (loc.dt.dayofyear - 15) / 365.25)
    E["hh"] = loc.dt.hour * 2 + loc.dt.minute / 30.0; E["hh_last"] = last.dt.hour * 2 + last.dt.minute / 30.0
    return E


def scale(X): return np.maximum(20.0, X.mid_mean24.to_numpy(float)) / 100      # price level, so that expensive periods do not dominate


def halfway(X):
    m = X.mid_last.astype(float); return (0.5 * (m + X.mid_d1.astype(float).fillna(m))).to_numpy()


class Premium:
    """Ridge regression per lead for imbalance minus within-day price."""
    def __init__(self, days, half_life=None, clip=50.0, alpha=1000.0, z=3.0):
        self.days, self.half_life, self.clip, self.alpha, self.z = days, half_life, clip, alpha, z

    def _x(self, X): return np.c_[np.ones(len(X)), np.clip(np.nan_to_num((X[LINEAR].to_numpy(float) - self.mu) / self.sd), -self.z, self.z)]

    def fit(self, d):
        end = d.start.max(); d = d[d.start >= end - pd.Timedelta(days=self.days)]
        self.mu, self.sd = d[LINEAR].mean().to_numpy(), d[LINEAR].std().to_numpy() + 1e-9
        age = ((end - d.start).dt.total_seconds() / 86400).to_numpy()
        w = 0.5 ** (age / self.half_life) if self.half_life else np.ones(len(d))
        X, y, lead = self._x(d), np.clip((d.sip - d.mid).to_numpy(float), -self.clip, self.clip), d.lead.to_numpy()
        pen = self.alpha * np.eye(X.shape[1]); pen[0, 0] = 0; self.W = np.zeros((13, X.shape[1]))
        for k in range(1, 13):
            i = lead == k; A = X[i] * w[i][:, None]; self.W[k] = np.linalg.solve(A.T @ X[i] + pen, A.T @ y[i])
        return self

    def predict(self, X): return (self._x(X) * self.W[X.lead.to_numpy(int)]).sum(1)


class Challenger(Trader):
    name = "Challenger"
    # weight: share of its own view against the quote's mid-price; theta: extra edge needed, £/MWh; step: added per trade in
    # the same half-hour; decay: share of its own price impact expected to remain half an hour later; smooth: weight on its
    # view of the same slot half an hour earlier
    PARAMS = dict(weight=0.7, theta=2.0, step=1.0, decay=0.3, smooth=0.2)

    def __init__(self, **params): self.p = {**self.PARAMS, **params}

    # ---- price view
    def fit(self, past):
        d = past[(past.start >= past.start.max() - pd.Timedelta(days=730)) & past.sip.notna() & past.mid.notna() & past.mid_last.notna()]
        d = d.sort_values(["start", "lead"], ascending=[True, False]); n = np.arange(len(d)) * 7919
        age = ((d.start.max() - d.start).dt.total_seconds() / 86400).to_numpy()
        half, third = n % 2 == 0, n % 3 == 0; X = inputs(d); s = scale(d); move = (d.mid - d.mid_last).to_numpy(float)
        tree = lambda **k: HistGradientBoostingRegressor(**{**dict(max_iter=250, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=150, max_features=0.5, random_state=0), **k})
        c = lambda y: np.clip(y, -150, 150)
        self.level = tree().fit(X[half], c(move)[half])
        self.recent = tree().fit(X[half], c(move / s)[half], sample_weight=0.5 ** (age[half] / 120))
        self.shape = tree(min_samples_leaf=100, max_features=0.4, random_state=1).fit(X[third], c((d.mid.to_numpy(float) - halfway(d)) / s)[third])
        self.premium = [Premium(730).fit(d), Premium(365).fit(d), Premium(730, half_life=180).fit(d)]

    def predict(self, X):
        E, s, last = inputs(X), scale(X), X.mid_last.to_numpy(float)
        move = (self.level.predict(E) + s * self.recent.predict(E) + s * self.shape.predict(E) + halfway(X) - last) / 3
        return last + move + np.mean([m.predict(X) for m in self.premium], axis=0)

    # ---- trading
    def new_day(self, n_slots): self.impact, self.view, self.now = [0.0] * n_slots, [None] * n_slots, None

    def act(self, q):
        p, s = self.p, q.slot; mid, h = (q.bid + q.offer) / 2, (q.offer - q.bid) / 2
        if self.now != (s, q.lead):                      # first look at this slot this half-hour: remove what is left of own impact
            self.now, self.n = (s, q.lead), 0
            old = self.view[s]; self.view[s] = q.forecast if old is None else (1 - p["smooth"]) * q.forecast + p["smooth"] * old
            self.impact[s] *= p["decay"]; self.anchor = mid - self.impact[s]
        else:                                            # called again after its own trade: the change in quote is its own impact
            self.n += 1; self.impact[s] += mid - self.last
        self.last = mid
        edge = p["weight"] * self.view[s] + (1 - p["weight"]) * self.anchor - mid
        if abs(edge) <= h + p["theta"] + p["step"] * self.n: return 0
        return 1 if edge > 0 else -1
