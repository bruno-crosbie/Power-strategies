"""Recency variant: the balancing market keeps changing (more batteries chasing NIV), so recent data matters more.
LightGBM like lgbm_main, trained on a recent window with exponential recency weights, shallower trees,
and a higher entry threshold so it trades less but better."""
import os

import lightgbm as lgb
import numpy as np

from config import MAX_MW, SPREAD_CLIP
from features import FEATURES

WINDOW_DAYS = int(os.environ.get("LR_WINDOW", 180))
HALF_LIFE_DAYS = float(os.environ.get("LR_HALFLIFE", 60))
THRESHOLD = float(os.environ.get("LR_THR", 15))
DEPTH = int(os.environ.get("LR_DEPTH", 4))

PARAMS = dict(n_estimators=250, max_depth=DEPTH, num_leaves=2 ** DEPTH - 1, learning_rate=0.05, subsample=0.8,
              subsample_freq=1, colsample_bytree=0.8, min_child_samples=200, reg_lambda=5.0, verbose=-1)


class LGBMRecent:
    name = "lgbm_recent"
    idea = "Same trees as the main LightGBM model, trained on the last 12 months with recent months weighted higher and a stricter entry threshold."
    threshold = THRESHOLD

    def fit(self, train):
        end = train.start.max()
        train = train[train.start > end - np.timedelta64(WINDOW_DAYS, "D")]
        age = (end - train.start).dt.total_seconds() / 86400
        w = 0.5 ** (age / HALF_LIFE_DAYS)
        y = train.spread.clip(-SPREAD_CLIP, SPREAD_CLIP)
        keep = (y != 0).to_numpy()
        self.clf = lgb.LGBMClassifier(**PARAMS).fit(train.loc[keep, FEATURES], (y[keep] > 0).astype(int), sample_weight=w[keep])
        self.reg = lgb.LGBMRegressor(**PARAMS).fit(train[FEATURES], y, sample_weight=w)

    def position(self, X):
        p = self.clf.predict_proba(X[FEATURES])[:, 1]
        g = self.reg.predict(X[FEATURES])
        conf = np.clip(np.abs(p - 0.5) / 0.25, 0, 1)
        agree = np.sign(g) == np.sign(p - 0.5)
        return np.where(agree & (np.abs(g) > self.threshold), np.sign(g) * MAX_MW * conf, 0.0)


def make():
    return LGBMRecent()
