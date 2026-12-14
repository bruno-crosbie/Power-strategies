"""Fade spot anchoring: sell the forward when recent spot has jumped unusually far toward/above it.

gap_rel = (spot_14 - last week's power forward) / last week's power forward. The gap is structurally
negative (quarterly forwards carry a premium), so we compare it with its own trailing median. If the gap is
much higher than usual, recent spot has spiked and the forward is assumed to have anchored upward on it, so
SELL power and gas forwards; if much lower than usual, BUY. Size = sign x min(1, 100 / last power forward),
which shrinks positions in the 2022 crisis when £/MWh moves were huge (Sharpe over lumpy £ P&L).

Grid (TRAIN only, both legs, best Sharpe with >= 15 active train weeks), lookback L x threshold k x sizing:
    L=13: k=0.05 sign -0.15 / scaled 0.08 | k=0.10 sign -0.26 / scaled -0.12 | k=0.20 sign 0.10 / scaled 0.56
    L=26: k=0.05 sign -0.01 / scaled 0.08 | k=0.10 sign  0.23 / scaled  0.62 | k=0.20 sign 0.23 / scaled 0.79 (17 wks) <- pick
"""
import numpy as np
import pandas as pd

NAME = "spot_anchor_gap_fade"
THESIS = "When recent spot is unusually far above (below) the forward relative to its normal gap, the forward has anchored too strongly on spot. Sells (buys) and holds until reversion."
L, K = 26, 0.20


def positions(df: pd.DataFrame) -> pd.DataFrame:
    gr = df.gap_spot_fwd / df.fwd_power_lag1
    dev = gr - gr.rolling(L, min_periods=L // 2).median()   # rows up to X only, all known before week X
    size = (100 / df.fwd_power_lag1).clip(upper=1)
    pos = np.where(dev > K, -1, np.where(dev < -K, 1, 0)) * size
    pos = np.asarray(pos, float)
    return pd.DataFrame({"power": pos, "gas": pos}, index=df.index)
