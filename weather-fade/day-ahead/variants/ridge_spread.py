"""Ridge regression on the D-1 09:00 weather view (plus lagged spreads from D-2 and earlier) to predict
NOTE: parameters were chosen before a forecast-timing fix (features.py). Figures quoted below are pre-fix;
current train/validation numbers are in results/leaderboard.json.
the intraday-minus-day-ahead spread per delivery hour; trade only when the prediction clears the cost.

Walk-forward: refit at the start of each delivery month on every delivery day strictly before it,
first predictions once >= 6 months of history exist. Hyperparameters were chosen by the same
walk-forward run on the train period only (delivery days <= TRAIN_END), see PARAMS.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

from config import COST_GBP_MWH

NAME = "ridge_spread"
THESIS = ("A linear model of this morning's wind, its momentum and model disagreement, temperature, solar, "
          "hour and recent spreads predicts when day-ahead is mispriced versus intraday; trade only when the "
          "predicted edge beats costs.")

MIN_HISTORY_DAYS = 182
# Chosen on train only (inner walk-forward over 2025 delivery months, by the worse of the two half-year daily-P&L Sharpes,
# among settings trading >= 500 hours; grid alpha 1..5000, clip 8..60, lags on/off).
PARAMS = {"alpha": 1000.0, "clip": 15.0, "lags": True}

BASE_COLS = ["wind_fc", "wind_pct", "disagree", "momentum", "temp_fc", "solar_fc", "weekend"]
LAG_COLS = ["lag2_same_hour", "lag2_7d_same_hour", "lag2_day_mean"]


def lag_features(df: pd.DataFrame, clip: float = 50.0) -> pd.DataFrame:
    """Realised spreads from delivery days <= D-2 only (D-1 prices are not all known at 09:00 on D-1)."""
    s = df.spread.clip(-clip, clip)
    piv = s.groupby([df.delivery_day, df.hour_uk]).mean().unstack()
    days = pd.date_range(piv.index.min(), piv.index.max(), freq="D")
    piv = piv.reindex(days)
    same = piv.shift(2)                                                   # value as of D-2
    same7 = piv.rolling(7, min_periods=3).mean().shift(2)                 # mean of D-8..D-2
    daymean = piv.mean(axis=1).shift(2)
    key = pd.MultiIndex.from_arrays([df.delivery_day, df.hour_uk])
    out = pd.DataFrame(index=df.index)
    out["lag2_same_hour"] = same.stack(future_stack=True).reindex(key).to_numpy()
    out["lag2_7d_same_hour"] = same7.stack(future_stack=True).reindex(key).to_numpy()
    out["lag2_day_mean"] = daymean.reindex(df.delivery_day).to_numpy()
    return out.fillna(0.0)


def design(df: pd.DataFrame, lags: bool) -> pd.DataFrame:
    X = df[BASE_COLS].astype(float).copy()
    X["solar_fc"] = X.solar_fc / 100.0
    for h in range(24):                                                   # hour one-hot (shape varies by hour)
        X[f"h{h}"] = (df.hour_uk == h).astype(float)
    X["m_sin"] = np.sin(2 * np.pi * df.month / 12)
    X["m_cos"] = np.cos(2 * np.pi * df.month / 12)
    # let the wind effect differ between day and night
    day = ((df.hour_uk >= 7) & (df.hour_uk <= 22)).astype(float)
    X["wind_x_day"] = X.wind_fc * day
    X["mom_x_day"] = X.momentum * day
    if lags:
        X = X.join(lag_features(df))
    return X


def walk_forward_predict(df: pd.DataFrame, alpha: float, clip: float, lags: bool) -> pd.Series:
    X = design(df, lags)
    y = df.spread
    month = df.delivery_day.dt.to_period("M")
    first_day = df.delivery_day.min()
    pred = pd.Series(np.nan, index=df.index)
    for m in sorted(month.unique()):
        start = m.start_time
        if (start - first_day).days < MIN_HISTORY_DAYS:
            continue
        tr = (df.delivery_day < start) & y.notna()
        te = month == m
        sc = StandardScaler().fit(X[tr])
        model = Ridge(alpha=alpha).fit(sc.transform(X[tr]), y[tr].clip(-clip, clip))
        pred[te] = model.predict(sc.transform(X[te]))
    return pred


def to_positions(pred: pd.Series, cost: float = COST_GBP_MWH) -> pd.Series:
    pos = np.where(pred > cost, 1, np.where(pred < -cost, -1, 0))
    return pd.Series(pos, index=pred.index)


def positions(df: pd.DataFrame) -> pd.DataFrame:
    pred = walk_forward_predict(df, **PARAMS)
    return pd.DataFrame({"position": to_positions(pred), "entry": df.da, "exit": df.mid}, index=df.index)
