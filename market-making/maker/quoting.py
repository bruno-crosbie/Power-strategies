"""Reference market maker: quotes around its fair price and moves both quotes after every trade."""
from __future__ import annotations

import numpy as np

from maker.fair_price import Ridge
from players import Maker


class ReferenceMaker(Maker):
    name = "Reference market maker"

    # £/MWh half-gap = base + width x recent forecast error; react: move per trade; keep: share of the move carried into
    # the next half-hour; spill: share passed to each neighbouring slot; skew: £/MWh per MW held
    PARAMS = dict(base=4.0, width=0.05, react=3.0, keep=0.3, spill=0.4, skew=0.2)

    def __init__(self, cap=6.0, hmin=1.0, **params):
        self.p = {**self.PARAMS, **params}; self.cap, self.hmin = cap, hmin
        self.model = Ridge()

    def fit(self, past): self.model.fit(past)
    def predict(self, X): return self.model.predict(X)

    def new_day(self, n_slots): self.carry = np.zeros(n_slots).tolist()

    def new_half_hour(self, first, last):
        for s in range(first, last + 1): self.carry[s] *= self.p["keep"]

    def quote(self, q):
        p = self.p
        h = min(self.cap, max(self.hmin, p["base"] + p["width"] * q.unc))
        centre = q.forecast + self.carry[q.slot] - p["skew"] * q.position
        return centre - h, centre + h

    def on_trade(self, slot, side, first, last):
        p = self.p; r = p["react"]
        self.carry[slot] += side * r
        for j in (1, 2, 3):
            if slot + j <= last: self.carry[slot + j] += side * r * p["spill"] ** j
            if slot - j >= first: self.carry[slot - j] += side * r * p["spill"] ** j
