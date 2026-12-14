"""Fair-value variant 1: forward vs weather-neutral spot level (premium measured against its own recent norm).

Each Sunday before week X, using only daily rows with day < week X:
  1. Fit log(spot) = a + b*wind_anom + c*temp_anom on the last N days (anomalies built exactly as in
     swarm.features: wind vs trailing-365d mean, temperature vs seasonal shape re-centred on the past year).
  2. Weather-neutral spot level = exp(mean over the last 14 days of log(spot) - b*wind_anom - c*temp_anom),
     i.e. what recent spot would have been under normal weather (anomaly = 0).
  3. Forward premium gap = log(F[X-1]) - log(neutral level). The "fair" premium (forward/spot ratio: term
     structure, seasonality, risk premium) is the median gap over the previous 26 weeks (past weeks only).
  4. z = gap - fair premium. Forward rich (z > band) -> short power; cheap (z < -band) -> long; else flat.
Gas is left flat (adding the power signal to gas lowered train Sharpe).

Train-only grid (12 combos, best train Sharpe with >= 15 active weeks):
  N in {56, 112, 224} days  x  band in {0.05, 0.10, 0.15, 0.20} (log points)
  -> N = 56, band = 0.05 (train Sharpe 1.22, 65 active weeks). Hard-coded below.
  (Also looked on train at an expanding-median premium and no premium; the 26-week rolling median was best.)
"""
import numpy as np
import pandas as pd

import data

NAME = "fair_value_level"
THESIS = ("The forward should sit at a stable premium to weather-neutral spot; when last week's forward is well above "
          "(below) that fair value relative to its recent premium, sell (buy) power.")

N_DAYS, LEVEL_DAYS, PREM_WEEKS, BAND = 56, 14, 26, 0.05


def _daily() -> pd.DataFrame:
    d = (data.load("spot").merge(data.load("wind"), on="day", how="outer")
         .merge(data.load("temp"), on="day", how="outer").sort_values("day").set_index("day"))
    doy = d.index.dayofyear
    raw = d.temp - (10.0 - 6.0 * np.cos(2 * np.pi * (doy - 18) / 365.25))      # swarm.seasonal_normal_temp
    d["ta"] = raw - raw.shift(1).rolling(365, min_periods=300).mean()
    d["wa"] = d.wind_mw / d.wind_mw.rolling(365, min_periods=300).mean() - 1
    d["ls"] = np.log(d.spot.clip(lower=5))
    return d.dropna(subset=["ta", "wa", "ls"])


def neutral_log_spot(weeks: pd.Series, n_days: int, level_days: int = LEVEL_DAYS) -> np.ndarray:
    """Weather-neutral log spot level for each week, from daily data strictly before the week starts."""
    d = _daily()
    out = []
    for wk in weeks:
        p = d[d.index < wk].tail(n_days)
        if len(p) < 40:
            out.append(np.nan)
            continue
        X = np.c_[np.ones(len(p)), p.wa, p.ta]
        b = np.linalg.lstsq(X, p.ls.values, rcond=None)[0]
        q = p.tail(level_days)
        out.append(float(np.mean(q.ls - b[1] * q.wa - b[2] * q.ta)))
    return np.array(out)


def positions(df: pd.DataFrame) -> pd.DataFrame:
    nl = pd.Series(neutral_log_spot(df.week, N_DAYS), index=df.index)
    gap = np.log(df.fwd_power_lag1) - nl
    prem = gap.shift(1).rolling(PREM_WEEKS, min_periods=8).median()     # past weeks only
    z = gap - prem
    pos = np.where(z > BAND, -1.0, np.where(z < -BAND, 1.0, 0.0))
    return pd.DataFrame({"power": pos, "gas": 0.0}, index=df.index)
