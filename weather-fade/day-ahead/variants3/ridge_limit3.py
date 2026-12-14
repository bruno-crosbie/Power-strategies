"""Round-3 ML variant B: the ridge spread model of ridge_spread3 plus the auction price itself, traded as
pre-set AUCTION LIMIT ORDERS.

Model: (mid − da) / L = base(x) + beta × (da / L − 1), L = da_prev_mean, x = ridge_spread3's pre-auction
design. Both base and beta are fitted walk-forward (monthly refit on delivery days strictly before the month,
>= 365 days of history). beta < 0: the market partly fades auction prints that are high/low relative to the
level implied by pre-auction information.

Orders, computed BEFORE the auction from base(x), beta and L only (the da price never sets them):
    buy  10 MW if da clears below  L × (1 + (TH/L − base) / beta)
    sell 10 MW if da clears above  L × (1 + (−TH/L − base) / beta)
i.e. trade only where the predicted spread at the clearing price beats ±TH £/MWh. No order if beta >= 0.

Settings chosen on TRAIN only (inner walk-forward Oct 2022 – Dec 2025, six half-year sub-periods), grid
target clip {0.3, 1.0} × alpha {100, 1000} × TH {4, 6, 8}; picked clip 1.0, alpha 1000, TH 6: train Sharpe
1.54, positive in every half-year (worst 0.81), and its neighbours (TH 4/8, alpha 100) all 1.40–1.56.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

from variants3.ridge_spread3 import design, level, months

NAME = "ridge_limit3"
THESIS = ("Bid limit orders around a ridge fair spread: when the auction clears far from where pre-auction "
          "residual demand, heat rate and recent spreads say it should, the intraday index partly reverts.")

PARAMS = {"clip": 1.0, "alpha": 1000.0, "th": 6.0}


def limits(df: pd.DataFrame, p: dict = PARAMS) -> tuple[pd.Series, pd.Series]:
    """Pre-auction buy-below and sell-above limit prices per delivery hour (NaN = no order)."""
    Z, lvl = design(df), level(df)
    y = (df.spread / lvl).clip(-p["clip"], p["clip"])
    dr = (df.da / lvl - 1).clip(-2, 2)                     # only used as a model input on PAST (training) rows
    base, beta = pd.Series(np.nan, index=df.index), pd.Series(np.nan, index=df.index)
    for tr, te in months(df):
        mu, sd = Z[tr].mean(), Z[tr].std().replace(0, 1)
        Zs = (Z - mu) / sd
        dsd = dr[tr].std()
        D = Zs[tr].assign(dr=dr[tr] / dsd)
        m = Ridge(alpha=p["alpha"]).fit(D, y[tr])
        c = pd.Series(m.coef_, index=D.columns)
        base[te] = m.intercept_ + Zs[te] @ c[Zs.columns]
        beta[te] = c["dr"] / dsd
    ok = beta < -1e-3
    buy_below = (lvl * (1 + (p["th"] / lvl - base) / beta)).where(ok)
    sell_above = (lvl * (1 + (-p["th"] / lvl - base) / beta)).where(ok)
    return buy_below, sell_above


def positions(df: pd.DataFrame) -> pd.DataFrame:
    buy_below, sell_above = limits(df)
    pos = np.where(df.da < buy_below, 1, np.where(df.da > sell_above, -1, 0))   # fill check at the clearing price
    return pd.DataFrame({"position": pos, "entry": df.da, "exit": df.mid}, index=df.index)
