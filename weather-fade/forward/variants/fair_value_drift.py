"""Fair-value variant 2: fade forward moves that the weather-neutral fair value does not confirm.

Each Sunday before week X, using only daily rows with day < week X, compute the weather-neutral spot level
exactly as in fair_value_level (log spot regressed on wind/temp anomalies over the last N days; last 14 days
evaluated at anomaly = 0). Then compare 4-week changes:
    z = [log F[X-1] - log F[X-5]] - [neutral(X) - neutral(X-4)]
If the forward has risen much more than weather-neutral fundamentals (z > band) it has over-reacted
(e.g. to weather that will normalise) -> short power; if it fell much more -> long; else flat. Gas flat.

Train-only grid (12 combos, best train Sharpe with >= 15 active weeks):
  N in {56, 112, 224} days  x  band in {0.05, 0.10, 0.15, 0.20} (log points)
  -> N = 112, band = 0.20 (train Sharpe 1.21, 35 active weeks). Hard-coded below.
"""
import numpy as np
import pandas as pd

from variants.fair_value_level import neutral_log_spot

NAME = "fair_value_drift"
THESIS = ("When the forward moves much more over a month than the weather-neutral spot level does, the excess is "
          "noise or weather over-reaction, so fade it.")

N_DAYS, LOOKBACK_WEEKS, BAND = 112, 4, 0.20


def positions(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values("week")
    nl = pd.Series(neutral_log_spot(df.week, N_DAYS), index=df.index)
    lf = np.log(df.fwd_power_lag1)
    lag_ok = (df.week - df.week.shift(LOOKBACK_WEEKS)).dt.days == 7 * LOOKBACK_WEEKS   # consecutive weeks only
    z = ((lf - lf.shift(LOOKBACK_WEEKS)) - (nl - nl.shift(LOOKBACK_WEEKS))).where(lag_ok)
    pos = np.where(z > BAND, -1.0, np.where(z < -BAND, 1.0, 0.0))
    return pd.DataFrame({"power": pos, "gas": 0.0}, index=df.index).reindex(df.index)
