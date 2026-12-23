"""Reference players of the multi-product contest. All prices are in units of the recent forecast error `unc`."""
from __future__ import annotations

import math

from engine2 import Maker, Trader


class ReferenceMaker(Maker):
    name = "Reference market maker"
    # half: mid-price to best quote; step: extra distance per level; size: lots at each level; react: move per lot traded;
    # keep: share of the move carried to the next hour; skew: shift per lot held
    PARAMS = dict(half=0.05, step=0.025, size=(1, 2, 3), react=0.02, keep=0.8, skew=0.01)

    def __init__(self, **p): self.p = {**self.PARAMS, **p}
    def reset(self): self.carry = {}

    def new_hour(self):
        for c in self.carry: self.carry[c] *= self.p["keep"]

    def quote(self, q):
        p = self.p; mid = q.forecast + q.unc * (self.carry.get(q.contract, 0.0) - p["skew"] * q.position / q.lot)
        L = [(q.unc * (p["half"] + i * p["step"]), s * q.lot) for i, s in enumerate(p["size"])]
        return [(mid - d, s) for d, s in L], [(mid + d, s) for d, s in L]

    def on_trade(self, q, side, mw): self.carry[q.contract] = self.carry.get(q.contract, 0.0) + side * self.p["react"] * mw / q.lot


class ReferenceTrader(Trader):
    name = "Reference trader"
    # trust: weight on its own view against the quote; theta: extra gain needed; gain: lots per unit of gain; share: largest part of the
    # pot tied up as deposits when opening
    PARAMS = dict(trust=0.6, theta=0.03, gain=12.0, share=0.4)

    def __init__(self, **p): self.p = {**self.PARAMS, **p}

    def act(self, q):
        if not q.bids or not q.offers: return 0
        p = self.p; bid, offer = q.bids[0], q.offers[0]; mid = (bid[0] + offer[0]) / 2; view = p["trust"] * q.forecast + (1 - p["trust"]) * mid
        for side, px, mw in ((1, offer[0], offer[1]), (-1, bid[0], bid[1])):
            closing = side * q.position < 0; g = side * (view - px) / q.unc - (0.0 if closing else p["theta"])
            if g <= 0: continue
            if not closing and q.free < (1 - p["share"]) * q.equity: return 0
            return side * min(mw, math.ceil(g * p["gain"]) * q.lot, abs(q.position) if closing else math.inf)
        return 0
