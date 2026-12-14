"""Steep-curve variant of intraday_fair_limit: the pull-back slope depends on how tight the system is.

Same walk-forward model and limit-order construction as intraday_fair_limit, but the coefficient on the
auction price varies with residual demand, the evening peak (16-19 UK) and weekends: on a steep, tight curve a
given auction surprise means something different than on a flat, windy one. Limits stay fixed pre-auction because
the slope uses only pre-auction inputs. K chosen on TRAIN only by the same rule from {3, 5, 8, 12, 20} £/MWh.
"""
import numpy as np
import pandas as pd

import variants3.intraday_fair_limit as base

NAME = "steep_curve_fair_limit"
THESIS = ("Auction over-reaction toward intraday fair value is sharper on a tight, steep supply curve; let the "
          "pull-back slope depend on residual demand and peak hours, then bid limits as in intraday_fair_limit.")


def positions(df: pd.DataFrame) -> pd.DataFrame:
    base.SLOPE_TERMS = True
    try:
        A, B = base.fit_lines(df)
        k = base.choose_k(df, A, B)
    finally:
        base.SLOPE_TERMS = False
    return pd.DataFrame({"position": base._orders(df, A, B, k), "entry": df.da, "exit": df.mid}, index=df.index)
