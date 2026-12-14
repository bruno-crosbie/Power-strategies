"""Tail hunter: most imbalance P&L sits in rare price spikes, so trade rarely and only when a spike is likely.
Two LightGBM classifiers estimate P(SIP - MID > +X) and P(SIP - MID < -X). Go 50 MW long (short) only when the
up (down) spike probability clears a high bar and the opposite spike probability is low; otherwise stay flat."""
import os

import lightgbm as lgb
import numpy as np

from config import MAX_MW
from features import FEATURES

PARAMS = dict(n_estimators=300, max_depth=5, num_leaves=31, learning_rate=0.05, subsample=0.8, subsample_freq=1,
              colsample_bytree=0.8, min_child_samples=100, verbose=-1)


def _extra(X):
    F = X[FEATURES].copy()
    F["niv_x_ngc"] = F.niv_last * np.sign(F.ngc_imbal)
    F["abs_spread_last"] = F.spread_last.abs()
    return F


class TailHunter:
    name = "tail_hunter"
    idea = "Trades only when a large imbalance price spike (above or below the market price) is predicted."
    X = float(os.environ.get("TAIL_X", 60))          # spike size, £/MWh
    bar = float(os.environ.get("TAIL_BAR", 0.25))     # min probability of the spike we bet on
    other = float(os.environ.get("TAIL_OTHER", 0.05)) # max probability of the opposite spike

    def fit(self, train):
        F = _extra(train)
        self.up = lgb.LGBMClassifier(**PARAMS).fit(F, (train.spread > self.X).astype(int))
        self.dn = lgb.LGBMClassifier(**PARAMS).fit(F, (train.spread < -self.X).astype(int))

    def position(self, X):
        F = _extra(X)
        pu, pd_ = self.up.predict_proba(F)[:, 1], self.dn.predict_proba(F)[:, 1]
        long = (pu >= self.bar) & (pd_ <= self.other)
        short = (pd_ >= self.bar) & (pu <= self.other)
        return np.where(long, MAX_MW, np.where(short, -MAX_MW, 0.0))


def make():
    return TailHunter()
