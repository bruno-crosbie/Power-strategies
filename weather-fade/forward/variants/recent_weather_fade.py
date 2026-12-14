"""Reference variant: fade the forward after an unusual recent weather spell.

Decided each Sunday from the last 14 days of metered wind and temperature (both public). A calm or cold
spell (wind anomaly below -15% or temperature anomaly below -2°C) pushes spot up; if the forward market
anchors on spot it rises too far, so SELL the forward. A windy or mild spell: BUY. Thresholds are round
numbers fixed in advance, not tuned.
"""
import numpy as np
import pandas as pd

NAME = "recent_weather_fade"
THESIS = "After a calm or cold fortnight the forward over-prices that weather persisting. Sells the forward, and buys after windy or mild spells."


def positions(df: pd.DataFrame) -> pd.DataFrame:
    tight = (df.wind_anom_14 < -0.15) | (df.temp_anom_14 < -2)
    loose = (df.wind_anom_14 > 0.15) | (df.temp_anom_14 > 2)
    pos = np.where(tight & ~loose, -1, np.where(loose & ~tight, 1, 0))
    return pd.DataFrame({"power": pos, "gas": pos}, index=df.index)
