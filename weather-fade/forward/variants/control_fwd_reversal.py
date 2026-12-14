"""CONTROL (no weather): short-term mean reversion of the forward itself.

Each Sunday, per product, look at the forward's 3-week move m = fwd_lag1 / fwd_lag4 - 1 (both public).
Position = -sign(m): sell after a rise, buy after a fall. Uses no weather, spot or gap data, so any weather
variant whose edge is no bigger than this one's is probably just generic forward price behaviour.

Chosen on TRAIN weeks only, grid direction {trend, reversal} x |m| threshold {0, 2%, 5%, 10%}, by train Sharpe:
reversal, threshold 0 (train Sharpe +0.84; trend-following was negative at every threshold, -0.92 at 0).
"""
import numpy as np
import pandas as pd

NAME = "control_fwd_reversal"
THESIS = ("CONTROL, no weather: the forward mean-reverts its own 3-week move, so sell after a rise and buy "
          "after a fall. Benchmark for whether weather variants add anything beyond generic price behaviour.")

THRESHOLD = 0.0   # chosen on train (see docstring)


def positions(df: pd.DataFrame) -> pd.DataFrame:
    out = {}
    for p in ("power", "gas"):
        m = df[f"fwd_{p}_lag1"] / df[f"fwd_{p}_lag4"] - 1
        out[p] = np.where(m.abs() > THRESHOLD, -np.sign(m), 0.0)
    return pd.DataFrame(out, index=df.index)
