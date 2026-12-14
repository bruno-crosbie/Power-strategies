"""Baseline 1: the system will do what it did in the last settled period.
If the last known SIP - MID gap was above the threshold, go long; below minus the threshold, go short."""
import numpy as np

from config import MAX_MW


class Persistence:
    name = "persistence"
    idea = "Bet the last settled half-hour's imbalance-vs-market gap repeats."
    threshold = 10.0

    def fit(self, train):
        pass

    def position(self, X):
        s = X.spread_last.to_numpy()
        return np.where(s > self.threshold, MAX_MW, np.where(s < -self.threshold, -MAX_MW, 0.0))


def make():
    return Persistence()
