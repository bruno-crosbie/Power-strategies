"""Round-3 ML variant A: ridge regression of the scale-free spread (mid − da) / da_prev_mean per delivery hour.

Inputs (all public at 09:00 UK on D-1): Elexon wind and demand forecasts (as residual demand relative to its
trailing 28-day level, the day's residual versus D-1's, wind share of demand, demand level), implied heat rate
of D-1's day-ahead prices (da_prev_mean / lagged gas), D-1's same-hour price relative to D-1's mean, D-2's
realised spread (same hour and daily mean, scaled by price level), the sign of D-2's wind forecast error,
weekend, hour dummies, and each feature interacted with four hour bands (night/day/peak/evening).
Open-Meteo columns are not used (they start mid-2024).

Walk-forward: refit at the start of each delivery month on every delivery day strictly before it; first
predictions once >= 365 days of history exist. Prediction × da_prev_mean gives £/MWh; trade long if > TH,
short if < −TH.

Settings chosen on TRAIN only (inner walk-forward Oct 2022 – Dec 2025, six half-year sub-periods), grid:
feature set {all, lags only} × hour-band interactions {no, yes} × target clip {0.3, 1.0} × alpha {1, 100, 1000}
× threshold {4, 6, 8}. Chosen by the WORST half-year Sharpe (stability), within a stable neighbourhood:
all features + interactions, clip 0.3, alpha 1000, TH 6 (train Sharpe 1.63, worst half-year 1.51; neighbours
alpha 100 / TH 8 all between 1.3 and 1.7).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

NAME = "ridge_spread3"
THESIS = ("A heavily regularised ridge on scale-free pre-auction inputs (residual demand vs its recent level, "
          "implied heat rate, D-2 spread) finds hours where the intraday index will sit clearly above or below the auction.")

MIN_HISTORY_DAYS = 365
PARAMS = {"clip": 0.3, "alpha": 1000.0, "th": 6.0}
COLS = ["res_rel", "res_day_rel", "res_vs_prev", "wind_share", "dem", "ihr_prev", "dprev_rel",
        "sp_d2", "sp_d2m", "werr", "weekend"]
BANDS = [(0, 6), (7, 15), (16, 19), (20, 23)]


def level(df: pd.DataFrame) -> pd.Series:
    return df.da_prev_mean.clip(lower=20)


def feats(df: pd.DataFrame) -> pd.DataFrame:
    X = pd.DataFrame(index=df.index)
    lvl, day = level(df), df.delivery_day
    dres = df.groupby("delivery_day").residual_fc.mean()            # the day's own forecast: known at 09:00 D-1
    tr = dres.rolling(28, min_periods=7).mean().shift(1)             # trailing level, past days only
    trs = dres.rolling(28, min_periods=7).std().shift(1)
    X["res_rel"] = (df.residual_fc - day.map(tr)) / day.map(trs)
    X["res_day_rel"] = (day.map(dres) - day.map(tr)) / day.map(trs)
    X["res_vs_prev"] = (df.residual_fc - day.map(dres.shift(1, freq="D"))) / day.map(trs)
    X["wind_share"] = df.elexon_wind_fc / df.elexon_demand_fc
    X["dem"] = df.elexon_demand_fc / 1e4
    X["ihr_prev"] = np.log(lvl / df.gas_sap.clip(lower=10))
    X["dprev_rel"] = df.da_prev_day / lvl - 1
    X["sp_d2"] = df.spread_d2 / lvl
    X["sp_d2m"] = df.spread_d2_mean / lvl
    X["werr"] = df.wind_err_d2 / 1000
    X["weekend"] = df.weekend
    X["hour"] = df.hour_uk
    return X


def design(df: pd.DataFrame) -> pd.DataFrame:
    X = feats(df)
    Z = X[COLS].fillna(0).copy()
    for h in range(24):
        Z[f"h{h}"] = (X.hour == h).astype(float)
    for c in COLS:
        for i, (a, b) in enumerate(BANDS):
            Z[f"{c}_b{i}"] = X[c].fillna(0) * X.hour.between(a, b)
    return Z


def months(df: pd.DataFrame):
    """(train mask, test mask) per delivery month with >= MIN_HISTORY_DAYS of strictly earlier history."""
    month = df.delivery_day.dt.to_period("M")
    first = df.delivery_day.min()
    for m in sorted(month.unique()):
        start = m.start_time
        if (start - first).days < MIN_HISTORY_DAYS:
            continue
        # D-1 intraday is not complete at 09:00 on D-1, so the first day of a month may only use fits up to
        # start - 2 days: drop the last day before the month from the fit.
        yield (df.delivery_day < start - pd.Timedelta(days=1)) & df.spread.notna(), month == m


def predict(df: pd.DataFrame, p: dict = PARAMS) -> pd.Series:
    Z, lvl = design(df), level(df)
    y = (df.spread / lvl).clip(-p["clip"], p["clip"])
    pred = pd.Series(np.nan, index=df.index)
    for tr, te in months(df):
        mu, sd = Z[tr].mean(), Z[tr].std().replace(0, 1)
        m = Ridge(alpha=p["alpha"]).fit((Z[tr] - mu) / sd, y[tr])
        pred[te] = m.predict((Z[te] - mu) / sd)
    return pred * lvl


def positions(df: pd.DataFrame) -> pd.DataFrame:
    p = predict(df)
    th = PARAMS["th"]
    pos = pd.Series(np.where(p > th, 1, np.where(p < -th, -1, 0)), index=df.index).where(p.notna(), 0)
    return pd.DataFrame({"position": pos, "entry": df.da, "exit": df.mid}, index=df.index)
