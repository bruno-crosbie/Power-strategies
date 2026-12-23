"""Reference players of the multi-product contest. All prices are in units of the recent forecast error `unc`."""
from __future__ import annotations

import math

from curve import PLAYERS, Curve
from engine2 import Maker, Trader
from options import price


class ReferenceMaker(Maker):
    name = "Reference market maker"
    # half: mid-price to best quote; step: extra distance per level; size: lots at each level; react: move per lot traded;
    # keep: share of the move carried to the next hour; skew: shift per lot held; vreact: change of volatility per option lot traded
    PARAMS = dict(half=0.05, step=0.025, size=(1, 2, 3), react=0.02, keep=0.8, skew=0.01, vreact=0.01)

    def __init__(self, **p): self.p = {**self.PARAMS, **p}
    def fit(self, past): self.curve = Curve(**PLAYERS["maker"]).fit(past)
    def predict(self, X): return self.curve.predict(X)
    def reset(self): self.carry = {}; self.vol = {}; self.held = {}

    def new_hour(self):
        for x in (self.carry, self.vol):
            for c in x: x[c] *= self.p["keep"]

    def shift(self, week):
        """Move of the week's price, in units of unc: past trades, and the position in the week and its options in week-ahead lots."""
        return self.carry.get(week, 0.0) - self.p["skew"] * sum(self.held.get(week, {}).values())

    # Options are priced from the same moved week-ahead price, so calls, puts and the week always agree.
    def quote(self, q):
        p = self.p; week = q.week if q.kind else q.contract; self.held.setdefault(week, {}).setdefault(q.contract, 0.0)
        if q.kind:
            self.held[week][q.contract] = price(q.forward, q.strike, q.sd, q.kind)[1] * q.position / q.lot
            F, sd = q.forward + q.unc * self.shift(week), q.sd * max(0.5, 1 + self.vol.get(week, 0.0)); mid, d = price(F, q.strike, sd, q.kind)
            wide = 0.4 + 0.6 * abs(d)
        else:
            self.held[week][q.contract] = q.position / q.lot; mid = q.forecast + q.unc * self.shift(week); wide = 1.0
        L = [(wide * q.unc * (p["half"] + i * p["step"]), s * q.lot) for i, s in enumerate(p["size"])]
        return [(mid - d, s) for d, s in L], [(mid + d, s) for d, s in L]

    def on_trade(self, q, side, mw):
        week = q.week if q.kind else q.contract; d = price(q.forward, q.strike, q.sd, q.kind)[1] if q.kind else 1.0
        self.carry[week] = self.carry.get(week, 0.0) + side * d * self.p["react"] * mw / q.lot
        if q.kind: self.vol[week] = self.vol.get(week, 0.0) + side * self.p["vreact"] * mw / q.lot


class ReferenceTrader(Trader):
    name = "Reference trader"
    # trust: weight on its own view against the quote; theta: extra gain needed; gain: lots per unit of gain; share: largest part of the
    # pot tied up as deposits when opening
    PARAMS = dict(trust=0.6, theta=0.03, gain=12.0, share=0.4)

    def __init__(self, **p): self.p = {**self.PARAMS, **p}
    def fit(self, past): self.curve = Curve(**PLAYERS["trader"]).fit(past)
    def predict(self, X): return self.curve.predict(X)

    def act(self, q):
        if not q.bids or not q.offers: return 0
        p = self.p; bid, offer = q.bids[0], q.offers[0]; mid = (bid[0] + offer[0]) / 2; view = p["trust"] * q.forecast + (1 - p["trust"]) * mid
        for side, px, mw in ((1, offer[0], offer[1]), (-1, bid[0], bid[1])):
            closing = side * q.position < 0; g = side * (view - px) / q.unc - (0.0 if closing else p["theta"])
            if g <= 0: continue
            if not closing and q.free < (1 - p["share"]) * q.equity: return 0
            return side * min(mw, math.ceil(g * p["gain"]) * q.lot, abs(q.position) if closing else math.inf)
        return 0
