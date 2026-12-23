"""Fair price: what the market maker expects the imbalance price of a slot to be.

One ridge regression per lead (12 models), refitted at the start of every month on the previous 365 days. The target is
the imbalance price minus the last published within-day price, clipped at ±£150/MWh so that price spikes do not set the
coefficients. Inputs are standardised and clipped at ±3 standard deviations. The model is linear, so each fair price
splits exactly into one contribution per input.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

GROUPS = {
    "Recent price": ["mid_last", "mid_mean24"],
    "Same time earlier": ["mid_d1", "mid_d7"],
    "Imbalance price gap": ["sip_last", "spread_2h", "spread_24h"],
    "System short or long": ["niv_last", "niv_2h", "niv_24h"],
    "Wind forecast": ["wind_fc", "wind_rev", "wind_ramp"],
    "Demand forecast": ["demand_fc", "demand_ramp"],
    "Outage notices": ["outage", "outage_new"],
    "Time of day": ["sp_sin", "sp_cos", "weekend"],
}
INPUTS = [c for g in GROUPS.values() for c in g]


class Ridge:
    def __init__(self, inputs=INPUTS, alpha=300.0, clip=150.0, window_days=365, z=3.0):
        self.inputs, self.alpha, self.clip, self.window, self.z = list(inputs), alpha, clip, window_days, z

    def _x(self, d, mu, sd):
        return np.clip(np.nan_to_num((d[self.inputs].to_numpy(float) - mu) / sd), -self.z, self.z)

    def fit(self, past: pd.DataFrame):
        d = past[past.start >= past.start.max() - pd.Timedelta(days=self.window)]
        d = d[d.sip.notna() & d.mid_last.notna()]
        self.mu = d[self.inputs].mean().to_numpy(); self.sd = d[self.inputs].std().to_numpy() + 1e-9
        self.w = {}
        for lead, e in d.groupby("lead"):
            X = np.c_[np.ones(len(e)), self._x(e, self.mu, self.sd)]
            y = np.clip((e.sip - e.mid_last).to_numpy(), -self.clip, self.clip)
            pen = self.alpha * np.eye(X.shape[1]); pen[0, 0] = 0
            self.w[lead] = np.linalg.solve(X.T @ X + pen, X.T @ y)
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        W = np.array([self.w[k] for k in X.lead])
        return X.mid_last.to_numpy() + W[:, 0] + (W[:, 1:] * self._x(X, self.mu, self.sd)).sum(1)

    def contributions(self, X: pd.DataFrame) -> pd.DataFrame:
        """£/MWh added by each input group to the last published within-day price; `base` is the constant."""
        W = np.array([self.w[k] for k in X.lead]); C = W[:, 1:] * self._x(X, self.mu, self.sd)
        out = {g: C[:, [self.inputs.index(c) for c in cs]].sum(1) for g, cs in GROUPS.items()}
        return pd.DataFrame({"base": W[:, 0], **out}, index=X.index)
