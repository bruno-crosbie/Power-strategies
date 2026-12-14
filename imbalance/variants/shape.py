"""Baseline 2, the half-hour shape: for each of the 48 half-hours, the trailing 28-day median of SIP - MID.
Long the half-hours where that median is clearly positive and was positive on most days, short the opposite."""
import numpy as np

from config import MAX_MW


class Shape:
    name = "shape"
    idea = "Trades the time-of-day pattern: half-hours where the imbalance price has been above the market price on average."
    min_median = 3.0       # £/MWh
    min_agree = 0.6        # share of the last 28 days with the same sign

    def fit(self, train):
        pass

    def position(self, X):
        med, pos = X.shape_median_28d.to_numpy(), X.shape_pos_frac_28d.to_numpy()
        long = (med > self.min_median) & (pos >= self.min_agree)
        short = (med < -self.min_median) & ((1 - pos) >= self.min_agree)
        return np.where(long, MAX_MW, np.where(short, -MAX_MW, 0.0))


def make():
    return Shape()
