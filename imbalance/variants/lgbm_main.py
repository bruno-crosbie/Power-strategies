"""Main model from the approved plan: two LightGBM models.
  * classifier: probability that SIP > MID in the target half-hour
  * regressor:  expected SIP - MID (clipped at +-SPREAD_CLIP so a few spikes don't dominate)
Trade only when both agree and the expected gap beats the threshold; size by the classifier's confidence."""
import lightgbm as lgb
import numpy as np

from config import MAX_MW, SPREAD_CLIP
from features import FEATURES

PARAMS = dict(n_estimators=500, max_depth=6, num_leaves=31, learning_rate=0.05, subsample=0.8, subsample_freq=1,
              colsample_bytree=0.8, min_child_samples=50, verbose=-1)


class LGBMMain:
    name = "lgbm_main"
    idea = "Gradient-boosted trees on system state, forecast errors, NESO indicated imbalance and calendar features."
    threshold = 10.0

    def fit(self, train):
        y = train.spread.clip(-SPREAD_CLIP, SPREAD_CLIP)
        keep = y != 0                                   # SIP defaults to MID when no balancing actions set it
        self.clf = lgb.LGBMClassifier(**PARAMS).fit(train.loc[keep, FEATURES], (y[keep] > 0).astype(int))
        self.reg = lgb.LGBMRegressor(**PARAMS).fit(train[FEATURES], y)

    def position(self, X):
        p = self.clf.predict_proba(X[FEATURES])[:, 1]
        g = self.reg.predict(X[FEATURES])
        conf = np.clip(np.abs(p - 0.5) / 0.25, 0, 1)
        agree = np.sign(g) == np.sign(p - 0.5)
        return np.where(agree & (np.abs(g) > self.threshold), np.sign(g) * MAX_MW * conf, 0.0)


def make():
    return LGBMMain()
