"""Swarm variant: explainable logistic regression on a handful of system-state features.
Predicts P(SIP > MID) on half-hours where the imbalance price was actually set by balancing actions
(non-zero gap), then trades 50 MW scaled by confidence when the probability is far enough from 0.5."""
import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from config import MAX_MW

BASE = ["niv_last", "niv_mean_2h", "ngc_imbal", "spread_mean_2h", "wind_err_mean_2h", "demand_err_mean_2h"]


def _x(X):
    Z = X[BASE].copy()
    ang = 2 * np.pi * X.sp / 48
    Z["sp_sin"], Z["sp_cos"] = np.sin(ang), np.cos(ang)
    return Z.fillna(0.0).to_numpy()


class LinearNIV:
    name = "linear_niv"
    idea = "Logistic regression on recent NIV, NESO indicated imbalance and forecast errors predicts the system direction."
    edge = float(os.environ.get("LIN_EDGE", 0.20))   # trade only when |p - 0.5| > edge

    def fit(self, train):
        nz = train[train.spread != 0]
        self.m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
        self.m.fit(_x(nz), (nz.spread > 0).astype(int))

    def position(self, X):
        d = self.m.predict_proba(_x(X))[:, 1] - 0.5
        conf = np.clip((np.abs(d) - self.edge) / 0.15, 0, 1)
        return np.where(np.abs(d) > self.edge, np.sign(d) * MAX_MW * np.maximum(conf, 0.3), 0.0)


def make():
    return LinearNIV()
