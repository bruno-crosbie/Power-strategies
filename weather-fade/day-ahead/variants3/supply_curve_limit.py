"""Reference round-3 variant: supply-curve fair value, traded with auction limit orders.

Fair value: the day-ahead price divided by the gas price ("implied heat rate") depends mainly on residual
demand (demand forecast − wind forecast). Fit, on training days only, the median implied heat rate in
residual-demand bins for each hour band; fair = that × gas price (lagged 10 days).
Orders, fixed before the auction: SELL if the auction clears above fair × (1 + BAND), BUY if below fair × (1 − BAND).
BAND is fixed at 25% in advance (not tuned): this is a reference, not a tuned strategy.
"""
import numpy as np
import pandas as pd

from config import TRAIN_END

NAME = "supply_curve_limit"
THESIS = "The auction departs from a fair value based on gas and residual demand and reverts intraday. Limit orders are placed against the departure."
BAND = 0.25


def positions(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["bin"] = pd.qcut(df.residual_fc, 20, labels=False, duplicates="drop")
    df["band"] = pd.cut(df.hour_uk, [-1, 6, 15, 19, 23], labels=False)
    train = df[df.delivery_day <= pd.Timestamp(TRAIN_END)]
    ihr = (train.da / train.gas_sap).groupby([train.bin, train.band]).median()
    fair = pd.Series(list(zip(df.bin, df.band))).map(ihr).values * df.gas_sap.values
    pos = np.where(df.da > fair * (1 + BAND), -1, np.where(df.da < fair * (1 - BAND), 1, 0))
    return pd.DataFrame({"position": pos, "entry": df.da, "exit": df.mid}, index=df.index)
