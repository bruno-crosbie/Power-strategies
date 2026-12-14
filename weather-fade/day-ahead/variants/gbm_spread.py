"""LightGBM quantile models of the intraday-minus-day-ahead spread per delivery hour, from the D-1 09:00
NOTE: parameters were chosen before a forecast-timing fix (features.py). Figures quoted below are pre-fix;
current train/validation numbers are in results/leaderboard.json.
weather view plus lagged spreads from D-2 and earlier. Long only if the lower quantile clears the cost,
short only if the upper quantile is below minus the cost.

Walk-forward: refit at the start of each delivery month on every delivery day strictly before it,
first predictions once >= 6 months of history exist. Hyperparameters were chosen by the same
walk-forward run on the train period only (delivery days <= TRAIN_END), see PARAMS.
"""
from __future__ import annotations

import lightgbm as lgb
import numpy as np
import pandas as pd

from config import COST_GBP_MWH
from variants.ridge_spread import lag_features

NAME = "gbm_spread"
THESIS = ("Small quantile-boosted trees on this morning's wind, momentum, model disagreement, temperature, solar, "
          "hour and recent spreads find hours where even a cautious spread forecast beats costs; trade only those.")

MIN_HISTORY_DAYS = 182
# Chosen on train only (inner walk-forward over 2025 delivery months): the setting with the best worse-half-year
# daily-P&L Sharpe among those trading >= 100 hours. q=0.2/0.3 essentially never trade (the spread is too noisy
# for a 20% quantile to clear £3), so q=0.45/0.55 was selected. Month is dropped: with ~1.5 years of data most
# test months were seen at most once, and trees split on it badly in the train walk-forward.
PARAMS = {"q": 0.45, "clip": 30.0, "rounds": 300, "leaves": 4, "lr": 0.05, "min_leaf": 1000, "lags": True,
          "month": False}

FEATS = ["wind_fc", "wind_pct", "disagree", "momentum", "temp_fc", "solar_fc", "hour_uk", "weekend", "month"]


def design(df: pd.DataFrame, lags: bool, month: bool = True) -> pd.DataFrame:
    X = df[FEATS if month else [f for f in FEATS if f != "month"]].astype(float).copy()
    if lags:
        X = X.join(lag_features(df))
    return X


def _fit(X, y, alpha, p):
    params = {"objective": "quantile", "alpha": alpha, "learning_rate": p["lr"], "num_leaves": p["leaves"],
              "max_depth": 2 if p["leaves"] <= 4 else 3, "min_data_in_leaf": p["min_leaf"], "feature_fraction": 0.8,
              "bagging_fraction": 0.8, "bagging_freq": 1, "lambda_l2": 1.0, "verbose": -1, "seed": 7,
              "num_threads": 4}
    return lgb.train(params, lgb.Dataset(X, y), num_boost_round=p["rounds"])


def walk_forward_predict(df: pd.DataFrame, p: dict) -> tuple[pd.Series, pd.Series]:
    X = design(df, p["lags"], p.get("month", True))
    y = df.spread
    month = df.delivery_day.dt.to_period("M")
    first_day = df.delivery_day.min()
    lo, hi = pd.Series(np.nan, index=df.index), pd.Series(np.nan, index=df.index)
    for m in sorted(month.unique()):
        start = m.start_time
        if (start - first_day).days < MIN_HISTORY_DAYS:
            continue
        tr = (df.delivery_day < start) & y.notna()
        te = month == m
        yt = y[tr].clip(-p["clip"], p["clip"])
        lo[te] = _fit(X[tr], yt, p["q"], p).predict(X[te])
        hi[te] = _fit(X[tr], yt, 1 - p["q"], p).predict(X[te])
    return lo, hi


def to_positions(lo: pd.Series, hi: pd.Series, cost: float = COST_GBP_MWH) -> pd.Series:
    pos = np.where(lo > cost, 1, np.where(hi < -cost, -1, 0))
    return pd.Series(pos, index=lo.index)


def positions(df: pd.DataFrame) -> pd.DataFrame:
    lo, hi = walk_forward_predict(df, PARAMS)
    return pd.DataFrame({"position": to_positions(lo, hi), "entry": df.da, "exit": df.mid}, index=df.index)
