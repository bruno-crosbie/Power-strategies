"""Tight-system evenings: sell the day-ahead peak when Elexon's forecasts say the evening is unusually tight.

Signal: residual_fc = Elexon demand forecast − Elexon wind forecast (both the vintage published by 09:00 UK
on D-1). For each delivery hour, z = (residual_fc − mean) / std over the SAME hour on the previous 28 delivery
days (D-28 .. D-1, whose forecasts were all public earlier). Past data only, no prices used.
Rule: in UK hours LO..HI, if z > THRESH, SELL 10 MW at day-ahead and buy back at the intraday index.

Train evidence (Oct 2021 to Dec 2025, peak 16-19h): the top decile of z had a mean spread (mid − da) of −£32/MWh,
negative in every year (2023 −£6, 2024 −£7, 2025 −£9 at z > 1): the auction prices in scarcity that intraday
(more wind than feared, demand response, interconnectors) usually takes back.

Grid (12 combos, TRAIN only, best train Sharpe with >= 300 traded hours):
    hours {17-19, 16-19, 15-20} x THRESH {0.75, 1.0, 1.25, 1.5}
    train Sharpe: 17-19: 1.78 / 1.68 / 1.61 / 1.47   16-19: 1.61 / 1.51 / 1.46 / 1.28   15-20: 1.29 / 1.24 / 1.25 / 1.16
    pick: 17-19h, THRESH 0.75 (1,205 train hours, £184,766, Sharpe 1.78).
"""
import numpy as np
import pandas as pd

NAME = "tight_evening_short"
THESIS = ("When Elexon's demand-minus-wind forecast makes an evening look unusually tight versus the last four weeks, "
          "the auction overprices scarcity and intraday clears lower: sell the evening peak.")
LO, HI, THRESH, LOOKBACK = 17, 19, 0.75, 28


def positions(df: pd.DataFrame) -> pd.DataFrame:
    p = df.pivot_table(index="delivery_day", columns="hour_uk", values="residual_fc").asfreq("D")
    roll = p.shift(1).rolling(LOOKBACK, min_periods=14)                 # previous 28 days only
    z = ((p - roll.mean()) / roll.std()).stack().rename("rz").reset_index()
    rz = df[["delivery_day", "hour_uk"]].merge(z, on=["delivery_day", "hour_uk"], how="left").rz.values
    pos = np.where(df.hour_uk.between(LO, HI).values & (rz > THRESH), -1, 0)
    return pd.DataFrame({"position": pos, "entry": df.da.values, "exit": df.mid.values}, index=df.index)
