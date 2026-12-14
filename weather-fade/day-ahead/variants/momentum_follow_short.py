"""Follow big upward D-2 -> D-1 wind revisions: sell day-ahead, buy back intraday.
NOTE: parameters were chosen before a forecast-timing fix (features.py). Figures quoted below are pre-fix;
current train/validation numbers are in results/leaderboard.json.

Decision at 09:00 UK on D-1. Inputs: momentum (lead-2 run minus lead-3 run, both public before the auction, capacity-factor units), both public
before the auction. Entry = day-ahead price, exit = intraday mid.

Threshold picked on TRAIN only (delivery days <= 2025-12-31), grid of 8 = momentum threshold
{0.03, 0.05, 0.07, 0.10} x side {short-only, both sides}, choosing best train Sharpe with >= 100 hours:
  0.10 short-only -> train Sharpe 0.80, 623 hours, £10.8k, £1.73/MWh  (0.10 both: 0.61; 0.07 short: 0.53;
  0.03 both: -2.37). The long side (follow downward revisions) never beat costs, so it is dropped.
"""
import numpy as np
import pandas as pd

NAME = "momentum_follow_short"
THESIS = ("When this morning's wind forecast is revised up a lot versus yesterday's, the auction under-reacts "
          "and intraday trades lower, so sell day-ahead and buy back intraday.")

MOMENTUM_UP = 0.10      # chosen on train grid, see docstring


def positions(df: pd.DataFrame) -> pd.DataFrame:
    pos = np.where(df.momentum >= MOMENTUM_UP, -1, 0)
    return pd.DataFrame({"position": pos, "entry": df.da, "exit": df.mid}, index=df.index)
