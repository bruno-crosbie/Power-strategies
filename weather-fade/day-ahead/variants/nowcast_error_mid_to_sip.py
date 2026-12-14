"""Nowcast error: the newest model analysis says the old forecast is running wrong; trade MID vs SIP.

THESIS: when the latest weather-model run (published after the day-ahead auction) shows wind over the
last few hours running above/below the D-1 forecast, that error persists into the next hours and intraday
prices it only partly, so the imbalance price settles in the error's direction.

TIMING (what is known when):
  * features.wind_latest = Open-Meteo previous_day0 for valid hour T', taken from the run initialised at
    floor6(T') (0-5 h lead; the 6-hourly stitching is visible as forecast jumps at 00/06/12/18 UTC in the data).
    It is NEVER used for its own hour (public only at floor6(T') + 8 h, after T').
  * For delivery hour T we use run R = floor6(T - 11 h). Its 6 valid hours R..R+5 have lead0 public at R + 8 h
    <= T - 3 h. Signal = mean over those 6 hours of (wind_latest - wind_l1), ensemble capacity factor
    (wind_l1 for those hours is an older run, public even earlier). R+8 h is always after the D-1 auction.
  * DECISION TIME for hour T = R + 8 h, i.e. 3-8 h before delivery.
ENTRY at MID (VWAP of that hour's continuous intraday trades; an approximation, since some intraday volume
for hour T can trade before the decision; the bulk trades in the last hours before gate closure).
EXIT at SIP (imbalance price, settled after delivery). P&L = position x (sip - mid). No price is an input.

PARAMETERS chosen on train only (delivery days <= 2025-12-31), from the grid
{top 5/10/20/30 % of |signal|} x {follow, fade}, best train P&L after £3 cost: top 5 %, direction
-1 (short when the model says wind is running ABOVE forecast: bet that MID under-reacts and SIP ends lower).
Threshold recomputed here from train rows only. NOTE: every grid point lost money on train after costs
(best: -£18.6k), so this variant is expected to be cut.
"""
import numpy as np
import pandas as pd

from config import TRAIN_END

NAME = "nowcast_error_mid_to_sip"
THESIS = "The latest model run shows the wind forecast in error and intraday under-prices this. Trades MID against the imbalance price."

TOP_FRACTION = 0.05       # chosen on train
DIRECTION = -1            # -1: more wind than forecast -> short at MID (chosen on train)
LAG = pd.Timedelta(hours=11)   # run R = floor6(T - 11h), public R + 8h <= T - 3h


def signal(df: pd.DataFrame) -> pd.Series:
    s = df.set_index("hour")
    err = s.wind_latest - s.wind_l1
    block = err.groupby(err.index.floor("6h")).mean()          # mean nowcast error per run block
    return pd.Series(block.reindex((df.hour - LAG).dt.floor("6h")).to_numpy(), index=df.index)


def positions(df: pd.DataFrame) -> pd.DataFrame:
    sig = signal(df)
    thr = sig[df.delivery_day <= pd.Timestamp(TRAIN_END)].abs().quantile(1 - TOP_FRACTION)
    pos = np.where(sig.abs() >= thr, DIRECTION * np.sign(sig), 0)
    pos = np.nan_to_num(pos).astype(int)
    return pd.DataFrame({"position": pos, "entry": df.mid, "exit": df.sip}, index=df.index)
