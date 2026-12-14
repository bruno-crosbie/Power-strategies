"""Walk-forward ridge regression of next week's % forward change on weather, spot-forward gap and momentum.

Per product (power, gas), each week i:
  inputs  x = [wind_anom_14, temp_anom_14, wind_anom_28, temp_anom_28,
               gap_spot_fwd / fwd_power_lag1   (spot vs forward, as a fraction),
               fwd_lag1 / fwd_lag4 - 1          (3-week forward momentum, %)]
  target  y = next / fwd - 1   (% change, so the 2022 crisis does not dominate)
  The model is refit every week on rows j <= i-2 only: row j's target needs F[j+1], which is public at the
  end of week j+1, i.e. by the Sunday before week i only when j+1 <= i-1. Fitting starts once >= 40 such rows exist.
  Features are z-scored on the fitting window; the prediction is compared with the in-sample std of the
  fitted values: |pred| < K * std -> flat, else position = sign(pred).

Hyperparameters chosen on TRAIN weeks only (grid alpha in {1, 10, 100, 1000} x K in {0, 0.5, 1}, by train
Sharpe of the combined book): alpha = 10, K = 0 (always in the market). Not touched after looking at validation.
"""
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

NAME = "ridge_weather_wf"
THESIS = ("Weather anomalies, the spot-forward gap and forward momentum jointly predict next week's % forward "
          "move; a walk-forward ridge (refit weekly on past weeks only) trades the sign when the signal is strong.")

ALPHA = 10.0   # chosen on train
K = 0.0        # chosen on train (train Sharpe 1.04 vs 0.88 at K=0.5; 45 train weeks traded)
MIN_ROWS = 40


def design(df: pd.DataFrame, p: str) -> pd.DataFrame:
    return pd.DataFrame({
        "wind14": df.wind_anom_14, "temp14": df.temp_anom_14,
        "wind28": df.wind_anom_28, "temp28": df.temp_anom_28,
        "gap": df.gap_spot_fwd / df.fwd_power_lag1,
        "mom": df[f"fwd_{p}_lag1"] / df[f"fwd_{p}_lag4"] - 1,
    }, index=df.index)


def positions(df: pd.DataFrame, alpha: float = ALPHA, k: float = K) -> pd.DataFrame:
    df = df.sort_values("week").reset_index(drop=True)
    out = pd.DataFrame(0.0, index=df.index, columns=["power", "gas"])
    for p in ("power", "gas"):
        X = design(df, p).values
        y = (df[f"next_{p}"] / df[f"fwd_{p}"] - 1).values      # target, only used on rows j <= i-2
        for i in range(len(df)):
            n = i - 1                                           # rows 0..i-2
            if n < MIN_ROWS:
                continue
            Xt, yt = X[:n], y[:n]
            mu, sd = Xt.mean(0), Xt.std(0) + 1e-9
            m = Ridge(alpha=alpha).fit((Xt - mu) / sd, yt)
            fit_sd = m.predict((Xt - mu) / sd).std()
            pred = m.predict(((X[i] - mu) / sd)[None, :])[0]
            out.loc[i, p] = np.sign(pred) if abs(pred) >= k * fit_sd else 0.0
    return out
