"""Gas-only: fade a forward rally that coincided with a cold fortnight (and a sell-off in a mild one).

mom = last gas forward / gas forward 4 weeks ago - 1 (both published before week X). If mom > M and
temp_anom_14 < -T, the gas forward has likely over-reacted to cold weather: SELL gas. If mom < -M and
temp_anom_14 > T: BUY gas. Size min(1, 100 / last gas forward in p/therm). Power flat.

Grid (TRAIN only, best Sharpe with >= 15 active weeks), M x T, train Sharpe (active weeks):
    M=0.05: T=0 0.56 (27)  T=1 0.60 (15) <- pick  T=2 0.57 (7, too few)
    M=0.10: T=0 0.34 (20)  T=1 0.36 (11)          T=2 0.27 (5)
    M=0.15: T=0 -0.04 (16) T=1 0.32 (10)          T=2 0.27 (5)
"""
import numpy as np
import pandas as pd

NAME = "gas_cold_rally_fade"
THESIS = "A gas forward that rose over the last month during cold weather has extended the cold too far forward. Sells it, and buys after a fall in mild weather."
M, T = 0.05, 1.0


def positions(df: pd.DataFrame) -> pd.DataFrame:
    mom = df.fwd_gas_lag1 / df.fwd_gas_lag4 - 1
    size = (100 / df.fwd_gas_lag1).clip(upper=1)
    pos = np.where((mom > M) & (df.temp_anom_14 < -T), -1, np.where((mom < -M) & (df.temp_anom_14 > T), 1, 0)) * size
    pos = np.asarray(pos, float)
    return pd.DataFrame({"power": 0.0, "gas": pos}, index=df.index)
