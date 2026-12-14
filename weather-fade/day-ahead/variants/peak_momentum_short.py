"""Upward wind revision into the evening peak: sell day-ahead, buy back intraday.
NOTE: parameters were chosen before a forecast-timing fix (features.py). Figures quoted below are pre-fix;
current train/validation numbers are in results/leaderboard.json.

Decision at 09:00 UK on D-1. Inputs: momentum (lead-2 run minus lead-3 run, both public before the auction) and the delivery hour, both known
before the auction. Entry = day-ahead price, exit = intraday mid.

Why the peak: extra wind displaces the most expensive (gas peaking) plant there, so an under-priced upward
revision moves price most in 16:00-19:59. Weather condition is required: on train, shorting every peak hour
without the revision filter gives Sharpe 0.48 (£1.05/MWh) versus 2.95 (£5.38/MWh) with it.

Parameters picked on TRAIN only (delivery days <= 2025-12-31), grid of 12 = momentum threshold
{0.02, 0.03, 0.05, 0.07} x hour window {16-19, 15-20, 06-09 + 16-19}, best train Sharpe with >= 100 hours:
  0.05, 16-19 -> train Sharpe 2.95, 428 hours, £23.0k, £5.38/MWh  (0.02/16-19: 2.85; 0.03/16-19: 2.69;
  worst 0.07/06-09+16-19: 1.66).
"""
import numpy as np
import pandas as pd

NAME = "peak_momentum_short"
THESIS = ("When the wind forecast for the evening peak is revised up overnight, day-ahead still prices in "
          "too much gas, so sell the peak hours day-ahead and buy back intraday.")

MOMENTUM_UP = 0.05          # chosen on train grid, see docstring
PEAK_HOURS = (16, 19)       # UK local hour of delivery, inclusive; chosen on train grid


def positions(df: pd.DataFrame) -> pd.DataFrame:
    sig = (df.momentum >= MOMENTUM_UP) & df.hour_uk.between(*PEAK_HOURS)
    pos = np.where(sig, -1, 0)
    return pd.DataFrame({"position": pos, "entry": df.da, "exit": df.mid}, index=df.index)
