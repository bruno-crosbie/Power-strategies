"""Round-3 features: one row per delivery hour from Oct 2021, only what was public at 09:00 UK on D-1.

New versus rounds 1-2:
  - Elexon's own wind (WINDFOR) and demand (NDF) forecasts, the latest vintage published by 09:00 UK on D-1.
    They go back to 2021, so the training history is ~4 years instead of ~1.5, and they are what the
    market itself looks at.
  - residual_fc = demand forecast − wind forecast: what gas plant has to cover.
  - gas_sap: daily gas price, lagged 10 days because ONS publishes it weekly.
  - fair_da: a simple supply-curve fair value for the day-ahead price, fitted per training window by
    variants themselves (see variants3/). Rows here just carry the ingredients.
  - da_prev_day: the day-ahead prices for D-1 (published around 10:00 on D-2, so known).
  - spread_d2: realised intraday − day-ahead spread on D-2 (D-1's intraday isn't finished at decision time).
  - wind_err_d2: how wrong Elexon's wind forecast was on D-2 (bias tends to persist).
  - Open-Meteo columns (wind_fc_om, disagree, temp_fc, solar_fc) from the round-2 build where available
    (from mid-2024, NaN before), using lead 2 as fixed after the timing review.

Auction limit orders: a variant may also condition on the day-ahead price ITSELF, but only as a limit
order fixed before the auction (e.g. "sell 10 MW if the auction clears above fair + £10"). That is how
a desk bids, and the harness treats it as filled at the clearing price. It must never use the
day-ahead price to set a threshold.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from config import TZ
from data import load
from config import DATA


def build() -> pd.DataFrame:
    px = load("da").merge(load("mid"), on="hour", how="left").merge(load("sip"), on="hour", how="left")
    px = px.merge(load("wind_actual"), on="hour", how="left")
    fc = pd.read_pickle(DATA / "elexon_fc.pkl")[["hour", "elexon_wind_fc", "elexon_demand_fc"]]
    df = px.merge(fc, on="hour", how="inner").sort_values("hour").reset_index(drop=True)

    local = df.hour.dt.tz_convert(TZ)
    df["delivery_day"] = (local + pd.Timedelta(hours=1)).dt.tz_localize(None).dt.normalize()
    df["hour_uk"] = local.dt.hour
    df["month"] = local.dt.month
    df["weekend"] = (local.dt.dayofweek >= 5).astype(int)
    df["spread"] = df.mid - df.da                                       # target for a long day-ahead position
    df["residual_fc"] = df.elexon_demand_fc - df.elexon_wind_fc

    # gas, lagged 10 days, averaged over the last 7 available days
    gas = pd.read_pickle(DATA / "gas_sap.pkl").set_index("day").gas_sap.asfreq("D")
    # extend to the last delivery day so recent days use the newest published price (still lagged 10+ days)
    gas = gas.reindex(pd.date_range(gas.index.min(), df.delivery_day.max())).ffill()
    gas_known = gas.rolling(7, min_periods=3).mean().shift(10)
    df["gas_sap"] = df.delivery_day.map(gas_known)

    # day-ahead prices for D-1 (known), same hour and daily mean
    key = df.set_index(["delivery_day", "hour_uk"]).da
    prev = key.copy()
    prev.index = prev.index.set_levels(prev.index.levels[0] + pd.Timedelta(days=1), level=0)
    df["da_prev_day"] = pd.Series(list(zip(df.delivery_day, df.hour_uk))).map(prev.groupby(level=[0, 1]).mean()).values
    daily_da = df.groupby("delivery_day").da.mean()
    df["da_prev_mean"] = df.delivery_day.map(daily_da.shift(1, freq="D"))

    # realised spread and wind forecast error on D-2 (complete by D-1 morning)
    df["wind_err"] = df.wind_mw - df.elexon_wind_fc
    d2 = df.groupby(["delivery_day", "hour_uk"])[["spread", "wind_err"]].mean()
    d2["wind_err_mw"] = d2.wind_err
    d2 = d2.clip(-50, 50)    # NOTE: this also clips wind_err (MW) to ±50, leaving roughly its sign. Round-3
                             # variants were tuned with it, so it is kept; wind_err_d2_mw is the unclipped value.
    d2.index = d2.index.set_levels(d2.index.levels[0] + pd.Timedelta(days=2), level=0)
    idx = pd.MultiIndex.from_arrays([df.delivery_day, df.hour_uk])
    df["spread_d2"] = d2.spread.reindex(idx).values
    df["wind_err_d2"] = d2.wind_err.reindex(idx).values
    df["wind_err_d2_mw"] = d2.wind_err_mw.reindex(idx).values
    df["spread_d2_mean"] = df.delivery_day.map(df.groupby("delivery_day").spread.mean().clip(-50, 50).shift(2, freq="D"))

    # Open-Meteo extras from round 2 (lead 2), where available
    try:
        import features as f2
        om = f2.build()[["hour", "wind_fc", "disagree", "momentum", "temp_fc", "solar_fc", "wind_pct", "disagree_median"]]
        df = df.merge(om.rename(columns={"wind_fc": "wind_fc_om"}), on="hour", how="left")
    except Exception:
        pass
    df.drop(columns=["wind_err"], inplace=True)
    return df.dropna(subset=["elexon_wind_fc", "elexon_demand_fc", "gas_sap", "da_prev_mean"]).reset_index(drop=True)
