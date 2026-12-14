"""Post-auction forecast revision: trade intraday (MID) against the imbalance price (SIP).

THESIS: a weather-model run published AFTER the 09:50 UK day-ahead auction moves the wind forecast;
if intraday mis-prices that revision, the imbalance price (which settles on what actually happened) will
disagree with MID in a predictable direction.

TIMING (what is known when), checked against the data, not just assumed:
  * Open-Meteo "previous_day1" (features.wind_l1) for valid hour T is stitched from 6-hourly runs:
    GFS and ICON show forecast jumps exactly at 00/06/12/18 UTC in lead1/lead2, so the run behind
    lead1(T) is initialised at floor6(T) - 24 h and lead2(T) at floor6(T) - 48 h.
  * A run is assumed public 8 h after its start, so lead1(T) is public at floor6(T) - 16 h, and
    lead2(T) at floor6(T) - 40 h (always before the D-1 auction).
  * DECISION TIME for hour T = floor6(T) - 16 h (<= T - 16 h). Only lead1(T), lead2(T) (ensemble 100 m wind
    -> capacity factor, averaged over WIND_SITES and the 3 models) and the fixed parameters below are used.
  * We only trade hours where the lead1 run became public AFTER the auction closed (09:50 Europe/London
    on D-1), i.e. where lead1 - lead2 contains genuinely post-auction information (~68% of hours).
ENTRY at MID (Elexon market index = volume-weighted price of that hour's continuous intraday trades,
most of which trade within a few hours of delivery, well after the decision; using a VWAP as the fill is an
approximation of a TWAP-style execution). EXIT at SIP (imbalance price, settled after delivery).
P&L = position x (sip - mid).  Neither mid nor sip is used for the decision.

PARAMETERS chosen on train only (delivery days <= 2025-12-31), from a small grid
{top 5/10/20/30 % of |revision|} x {follow, fade}, picking the best train P&L after the £3 cost:
top 5 % of |lead1 - lead2| among post-auction train hours, FOLLOW the revision (long when wind is revised up),
i.e. the bet that MID over-reacts to the revision and SIP comes back. The threshold is recomputed here from
train rows only. NOTE: every grid point lost money on train after costs (best: -£12k, Sharpe -3.3), so this
variant is expected to be cut; it is kept as the honest test of the hypothesis.
"""
import numpy as np
import pandas as pd

from config import TRAIN_END, TZ

NAME = "revision_mid_to_sip"
THESIS = "Intraday over-reacts to wind forecast runs published after the auction. Trades at MID and settles at the imbalance price."

TOP_FRACTION = 0.05       # chosen on train
DIRECTION = +1            # +1 = follow the revision (chosen on train)
PUBLISH_DELAY = pd.Timedelta(hours=8)


def lead1_public_time(hour: pd.Series) -> pd.Series:
    return hour.dt.floor("6h") - pd.Timedelta(hours=24) + PUBLISH_DELAY


def auction_close_utc(delivery_day: pd.Series) -> pd.Series:
    local = delivery_day - pd.Timedelta(days=1) + pd.Timedelta(hours=9, minutes=50)
    return local.dt.tz_localize(TZ, ambiguous="NaT", nonexistent="shift_forward").dt.tz_convert("UTC")


def positions(df: pd.DataFrame) -> pd.DataFrame:
    rev = df.wind_l1 - df.wind_l2
    post = lead1_public_time(df.hour) > auction_close_utc(df.delivery_day)
    train = (df.delivery_day <= pd.Timestamp(TRAIN_END)) & post
    thr = rev[train].abs().quantile(1 - TOP_FRACTION)
    pos = np.where(post & (rev.abs() >= thr), DIRECTION * np.sign(rev), 0).astype(int)
    return pd.DataFrame({"position": pos, "entry": df.mid, "exit": df.sip}, index=df.index)
