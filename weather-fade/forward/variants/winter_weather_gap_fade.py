"""Winter-only weather fade, confirmed by spot: fade a cold/calm (or mild/windy) fortnight only when spot
actually reacted to it.

Oct-Mar only. Tight = wind_anom_14 < -W or temp_anom_14 < -T; loose = the mirror. Spot-confirmed means the
relative spot-forward gap (gap_spot_fwd / last power forward) is above (below) its trailing 13-week median.
Tight & spot high -> SELL power and gas; loose & spot low -> BUY. Size min(1, 100 / last power forward).

Grid (TRAIN only, best Sharpe with >= 15 active weeks), W x T x legs (both / power-only), train Sharpe:
    W=0.1 T=1: 0.06 / -0.39   W=0.1 T=2: 0.06 / -0.39
    W=0.2 T=1: 0.51 / -0.00   W=0.2 T=2: 0.37 / -0.15
    W=0.3 T=1: 0.71 / 0.21    W=0.3 T=2: 0.85 (15 wks) / 0.35   <- pick W=0.3, T=2, both legs
"""
import numpy as np
import pandas as pd

NAME = "winter_weather_gap_fade"
THESIS = "In winter, a strongly calm/cold (windy/mild) fortnight that has raised (lowered) spot causes the forward to over-price that weather persisting. Sells (buys) the forward."
W, T = 0.3, 2.0


def positions(df: pd.DataFrame) -> pd.DataFrame:
    winter = df.week.dt.month.isin([10, 11, 12, 1, 2, 3])
    gr = df.gap_spot_fwd / df.fwd_power_lag1
    spot_hi = gr > gr.rolling(13, min_periods=6).median()
    tight = (df.wind_anom_14 < -W) | (df.temp_anom_14 < -T)
    loose = (df.wind_anom_14 > W) | (df.temp_anom_14 > T)
    size = (100 / df.fwd_power_lag1).clip(upper=1)
    pos = np.where(winter & tight & ~loose & spot_hi, -1, np.where(winter & loose & ~tight & ~spot_hi, 1, 0)) * size
    pos = np.asarray(pos, float)
    return pd.DataFrame({"power": pos, "gas": pos}, index=df.index)
