"""CONTROL (weather ablation of ridge_weather_wf): the identical walk-forward ridge with the four weather
columns removed, keeping only the spot-forward gap and forward momentum.

Same target, same refit rule (rows j <= i-2, start at 40 rows), same alpha = 10 and K = 0 as ridge_weather_wf,
copied, not re-tuned. If ridge_weather_wf does not beat this, its weather inputs add nothing.
"""
import pandas as pd

from variants import ridge_weather_wf as base

_FULL_DESIGN = base.design

NAME = "ridge_noweather_wf"
THESIS = ("CONTROL (weather ablation): the same walk-forward ridge as ridge_weather_wf but using only the "
          "spot-forward gap and forward momentum, to isolate what the weather inputs contribute.")


def design(df: pd.DataFrame, p: str) -> pd.DataFrame:
    return _FULL_DESIGN(df, p)[["gap", "mom"]]


def positions(df: pd.DataFrame) -> pd.DataFrame:
    base.design = design            # swap the design matrix, reuse the identical fitting loop
    try:
        return base.positions(df, base.ALPHA, base.K)
    finally:
        base.design = _FULL_DESIGN
