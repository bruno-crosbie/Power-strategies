"""Forecast-error variant: the system goes short when wind under-delivers or demand over-delivers versus
forecast, and those errors persist for hours. Uses only forecast-error / revision features.
Metered wind (FUELHH) sits systematically below WINDFOR, so wind errors are de-biased per half-hour
using the trailing mean over the last 90 days of the training data."""
import lightgbm as lgb
import numpy as np
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from config import MAX_MW, SPREAD_CLIP

BASE = ["wind_err_last", "wind_err_mean_2h", "demand_err_last", "demand_err_mean_2h",
        "wind_rev", "wind_fc", "wind_share_fc", "ngc_imbal", "sp"]
SETTING = dict(model="ridge", threshold=4.0, bias_days=90)


class ForecastError:
    name = "forecast_error"
    idea = "Trades on recent wind and demand forecast errors. Wind below forecast or demand above forecast leaves the system short."

    def __init__(self, **kw):
        self.s = {**SETTING, **kw}

    def _feats(self, X):
        F = X[BASE].copy()
        lag_sp = (X.sp - 5) % 48                                 # half-hour of the latest settled period
        b = lag_sp.map(self.bias).fillna(self.bias_all).to_numpy()
        F["wind_err_db"] = X.wind_err_last.to_numpy() - b
        F["wind_err_2h_db"] = X.wind_err_mean_2h.to_numpy() - b
        F["net_err"] = F.demand_err_mean_2h - F.wind_err_2h_db  # + = system likely short
        return F.fillna(0.0)

    def fit(self, train):
        recent = train[train.start >= train.start.max() - np.timedelta64(self.s["bias_days"], "D")]
        lag_sp = (recent.sp - 5) % 48
        self.bias = recent.wind_err_last.groupby(lag_sp).mean()
        self.bias_all = float(recent.wind_err_last.mean())
        F = self._feats(train)
        y = train.spread.clip(-SPREAD_CLIP, SPREAD_CLIP)
        if self.s["model"] == "lgbm":
            self.m = lgb.LGBMRegressor(n_estimators=200, max_depth=4, num_leaves=15, learning_rate=0.05,
                                       min_child_samples=200, subsample=0.8, subsample_freq=1, verbose=-1).fit(F, y)
        else:
            self.m = make_pipeline(StandardScaler(), Ridge(alpha=10.0)).fit(F, y)

    def position(self, X):
        g = self.m.predict(self._feats(X))
        t = self.s["threshold"]
        return np.where(g > t, MAX_MW, np.where(g < -t, -MAX_MW, 0.0))


def make():
    return ForecastError()
