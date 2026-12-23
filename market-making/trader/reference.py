"""Reference trader: its own price view from boosted trees; trades when the quote looks wrong by enough.

It stands in until the opposing chat submits its entry and is the starting point given to that chat.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from dataset import FEATURES
from players import Trader

INPUTS = list(FEATURES)


class ReferenceTrader(Trader):
    name = "Reference trader"
    # trust: weight on its own view against the maker's mid-price; theta: extra edge needed, £/MWh
    PARAMS = dict(trust=0.4, theta=1.0)

    def __init__(self, **params): self.p = {**self.PARAMS, **params}

    def fit(self, past: pd.DataFrame):
        d = past[(past.start >= past.start.max() - pd.Timedelta(days=365)) & past.sip.notna() & past.mid_last.notna()]
        y = np.clip(d.sip - d.mid_last, -150, 150)
        self.m = HistGradientBoostingRegressor(max_iter=120, learning_rate=0.06, max_leaf_nodes=15, min_samples_leaf=400,
                                               random_state=0).fit(d[INPUTS], y)

    def predict(self, X): return X.mid_last.to_numpy() + self.m.predict(X[INPUTS])

    def act(self, q):
        mid = (q.bid + q.offer) / 2; h = (q.offer - q.bid) / 2
        edge = self.p["trust"] * (q.forecast - mid)
        return 0 if abs(edge) - h <= self.p["theta"] else (1 if edge > 0 else -1)
