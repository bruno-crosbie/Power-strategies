"""Turns raw downloads into one row per delivery hour, using only what was known at 09:00 UK on D-1.

THE TIMING RULE
The N2EX auction for delivery day D closes at 09:50 UK on D-1, and a delivery day runs 23:00-23:00 UK.
We decide at 09:00 UK on D-1, so every input must be public by then.
Open-Meteo's previous_dayK value for valid hour T comes from the 6-hourly run started at floor6(T) - 24K h,
public ~8 h after it starts. Lead 1 for hours from 06 UTC on D is a D-1 06/12/18Z run, published AFTER the
auction, so it is NOT used for day-ahead decisions. (An earlier version did use it: a swarm agent caught it.)
  - wind_fc, disagree, temp_fc, solar_fc = lead 2 (public by 02:00 UTC on D-1 at the latest)
  - wind_prev = lead 3, momentum = wind_fc - wind_prev (how the forecast moved over the previous day)
  - "Extreme" and "disagree more than usual" compare with the previous 90 delivery days only.
Raw wind_l1/wind_l2/wind_l3 are kept for intraday variants that decide later and check timing themselves.
wind_latest (lead 0) and metered wind are only for checking the thesis after the fact.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from config import CLIMATE_WINDOW_DAYS, LEAD_NOW, LEAD_PREV, TZ
from data import load

CUT_IN, RATED, CUT_OUT = 3.0, 12.0, 25.0     # m/s, a generic turbine power curve


def capacity_factor(v):
    """Wind speed (m/s) -> fraction of rated output: cubic between cut-in and rated, zero above cut-out."""
    v = np.asarray(v, dtype=float)
    cf = np.clip((v ** 3 - CUT_IN ** 3) / (RATED ** 3 - CUT_IN ** 3), 0, 1)
    return np.where(v >= CUT_OUT, 0.0, cf)


def _trailing_rank(values: pd.Series, day: pd.Series, window: int) -> tuple[pd.Series, pd.Series]:
    """For each row: percentile of its value among all rows from the previous `window` delivery days
    (strictly before its own day), and the median of that window. NaN until a full window exists."""
    by_day = {d: np.sort(v.dropna().to_numpy()) for d, v in values.groupby(day)}
    days = sorted(by_day)
    pct, med = pd.Series(np.nan, index=values.index), pd.Series(np.nan, index=values.index)
    for i, d in enumerate(days):
        if i < window:
            continue
        past = np.sort(np.concatenate([by_day[x] for x in days[i - window:i]]))
        idx = day.index[day == d]
        v = values.loc[idx].to_numpy()
        pct.loc[idx] = np.searchsorted(past, v, side="right") / len(past)
        med.loc[idx] = np.median(past)
    return pct, med


def build() -> pd.DataFrame:
    fc = load("forecasts")
    leads = ["lead0", "lead1", "lead2", "lead3"]
    now, prev = f"lead{LEAD_NOW}", f"lead{LEAD_PREV}"
    wind = fc[fc["var"] == "wind_speed_100m"].copy()
    for k in leads:
        wind[k] = capacity_factor(wind[k])
    per_model = wind.groupby(["hour", "model"])[leads].mean()      # GB average per model
    ens = per_model.groupby("hour").mean()                         # ensemble of models
    w = pd.DataFrame({
        "wind_fc": ens[now],                                       # newest forecast public before the auction
        "wind_prev": ens[prev],                                    # the run a day earlier
        "wind_latest": ens.lead0,                                  # thesis check only
        "wind_l1": ens.lead1, "wind_l2": ens.lead2, "wind_l3": ens.lead3,
        "disagree": per_model[now].groupby("hour").std(),         # spread across ECMWF, GFS, ICON
    })
    w["momentum"] = w.wind_fc - w.wind_prev
    other = fc[fc["var"] != "wind_speed_100m"].groupby(["hour", "var"])[now].mean().unstack()
    w["temp_fc"] = other["temperature_2m"]
    w["solar_fc"] = other["shortwave_radiation"]

    px = load("da").merge(load("mid"), on="hour", how="left").merge(load("sip"), on="hour", how="left")
    px = px.merge(load("wind_actual"), on="hour", how="left")
    df = px.merge(w.reset_index(), on="hour", how="inner").sort_values("hour").reset_index(drop=True)

    local = df.hour.dt.tz_convert(TZ)
    df["delivery_day"] = (local + pd.Timedelta(hours=1)).dt.tz_localize(None).dt.normalize()   # 23:00-23:00 UK
    df["hour_uk"] = local.dt.hour
    df["month"] = local.dt.month
    df["weekend"] = (local.dt.dayofweek >= 5).astype(int)
    df["spread"] = df.mid - df.da                                       # what a long day-ahead position earns

    df["wind_pct"], _ = _trailing_rank(df.wind_fc, df.delivery_day, CLIMATE_WINDOW_DAYS)
    _, df["disagree_median"] = _trailing_rank(df.disagree, df.delivery_day, CLIMATE_WINDOW_DAYS)
    return df.dropna(subset=["wind_pct", "da"]).reset_index(drop=True)
