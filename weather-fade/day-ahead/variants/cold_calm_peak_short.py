"""Cold, calm evening peaks: fade the day-ahead scarcity premium.
NOTE: parameters were chosen before a forecast-timing fix (features.py). Figures quoted below are pre-fix;
current train/validation numbers are in results/leaderboard.json.

Decision at 09:00 UK on D-1. Inputs: temp_fc (D-1 00Z run), wind_pct (percentile of this morning's wind
forecast versus the previous 90 delivery days only) and the delivery hour. Entry = day-ahead, exit = intraday mid.

Parameters picked on TRAIN only (delivery days <= 2025-12-31), grid of 12 = temp ceiling {5, 7, 9} C
x wind_pct ceiling {none, 0.5} x hours {16-19, 16-20}, best train Sharpe with >= 100 hours:
  7 C, wind_pct < 0.5, 16-19 -> train Sharpe 0.74, 242 hours, £32.8k, £13.57/MWh  (all 12 combos between
  0.46 and 0.74). P&L is lumpy: a few scarcity spikes do much of the work (train median spread ~ -4 £/MWh).
"""
import numpy as np
import pandas as pd

NAME = "cold_calm_peak_short"
THESIS = ("On cold, below-normal-wind evenings the auction pays up for scarcity that rarely shows up intraday, "
          "so sell the peak day-ahead and buy back intraday.")

TEMP_MAX_C = 7.0            # chosen on train grid, see docstring
WIND_PCT_MAX = 0.5          # chosen on train grid
PEAK_HOURS = (16, 19)       # chosen on train grid


def positions(df: pd.DataFrame) -> pd.DataFrame:
    sig = (df.temp_fc <= TEMP_MAX_C) & (df.wind_pct < WIND_PCT_MAX) & df.hour_uk.between(*PEAK_HOURS)
    pos = np.where(sig, -1, 0)
    return pd.DataFrame({"position": pos, "entry": df.da, "exit": df.mid}, index=df.index)
