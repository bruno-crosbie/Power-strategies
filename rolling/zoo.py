"""Model comparison under the same rolling scheme: six model families x six training windows.

Every model is refitted on the 1st of each month from Sep 2021 on the trailing window (gap 1 day),
with the same target clip (+/- £100), input clip (mean +/- 3 std of the window) and position rule as
the ridge engine. Classifier output p = P(SIP > MID) is mapped to a predicted spread of (2p - 1) * 40.
Tree, kNN and MLP fits use at most 30,000 randomly drawn training rows (seed 0) to bound run time.
Output: rolling/results/zoo.json with daily P&L for every model and window.
Run: python rolling/zoo.py  (about 20-30 min on 4 cores)
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from joblib import Parallel, delayed

from engine import SEL_END, Cfg, Data, summary

ROOT = Path(__file__).resolve().parent
WINDOWS = [30, 90, 180, 365, 730, 0]          # 0 = expanding (all history)
MODELS = ["ridge", "logistic", "lgbm", "extratrees", "knn", "mlp"]
MAX_ROWS = 30000


def make(name, n=1):
    from sklearn.ensemble import ExtraTreesRegressor
    from sklearn.linear_model import LogisticRegression, Ridge
    from sklearn.neighbors import KNeighborsRegressor
    from sklearn.neural_network import MLPRegressor
    if name == "ridge": return Ridge(alpha=0.1 * n)   # = alpha 0.1 on the correlation scale, as in the engine
    if name == "logistic": return LogisticRegression(C=1.0, max_iter=300)
    if name == "lgbm":
        import lightgbm as lgb
        return lgb.LGBMRegressor(n_estimators=200, learning_rate=0.05, num_leaves=15, min_child_samples=100,
                                 subsample=0.8, subsample_freq=1, colsample_bytree=0.8, objective="huber", alpha=30, verbose=-1, n_jobs=1)
    if name == "extratrees": return ExtraTreesRegressor(n_estimators=60, max_depth=10, min_samples_leaf=50, max_features=0.6, n_jobs=1, random_state=0)
    if name == "knn": return KNeighborsRegressor(n_neighbors=100)
    if name == "mlp": return MLPRegressor(hidden_layer_sizes=(32, 16), alpha=1e-3, max_iter=80, early_stopping=True, random_state=0)


def one(name, window, D: Data, c: Cfg):
    rng = np.random.default_rng(0)
    pnl = np.zeros(D.D); t0 = time.time()
    months = pd.date_range(D.days[D.first], D.days[-1], freq="MS")
    starts = [D.days.get_loc(m) for m in months] + [D.D]
    for r, r_end in zip(starts[:-1], starts[1:]):
        a = 0 if window == 0 else max(0, r - c.gap - window)
        lo, hi = D.row0[a], D.row0[r - c.gap]
        ok = D.ok[lo:hi]
        X, y = D.X[lo:hi][ok], np.clip(D.s[lo:hi][ok], -c.clip, c.clip)
        if len(y) < 500: continue
        mu, sd = X.mean(0), X.std(0) + 1e-9
        X = np.clip(X, mu - c.xclip * sd, mu + c.xclip * sd)
        if name in ("extratrees", "knn", "mlp") and len(y) > MAX_ROWS:
            i = rng.choice(len(y), MAX_ROWS, replace=False); X, y = X[i], y[i]
        Z = (X - mu) / sd
        m = make(name, len(y))
        if name == "logistic": m.fit(Z, (y > 0).astype(int))
        else: m.fit(Z, y)
        pa, pb = D.row0[r], D.row0[r_end]
        Xp = np.clip(np.nan_to_num(D.X[pa:pb]), mu - c.xclip * sd, mu + c.xclip * sd)
        Zp = (Xp - mu) / sd
        pred = (2 * m.predict_proba(Zp)[:, 1] - 1) * 40 if name == "logistic" else m.predict(Zp)
        mag = np.abs(pred); okp = D.ok[pa:pb]
        pos = np.where(okp & (mag >= c.theta), np.sign(pred) * c.mw * np.minimum(1, mag / c.full), 0)
        p = pos * 0.5 * np.nan_to_num(D.s[pa:pb]) - c.cost * np.abs(pos) * 0.5
        np.add.at(pnl, D.day[pa:pb], p)
    return name, window, pnl, time.time() - t0


if __name__ == "__main__":
    D = Data(); c = Cfg()
    se = int((SEL_END - D.days[0]) / pd.Timedelta(days=1))
    only = sys.argv[1:]                        # e.g. "python zoo.py ridge" reruns one family and merges it
    jobs = [(m, w) for m in (only or MODELS) for w in WINDOWS]
    res = Parallel(n_jobs=4, verbose=5)(delayed(one)(m, w, D, c) for m, w in jobs)
    prev = json.loads((ROOT / "results/zoo.json").read_text()) if only and (ROOT / "results/zoo.json").exists() else None
    out = prev or {"models": MODELS, "windows": WINDOWS, "first": D.first, "sel_end": se, "days": D.D, "pnl": {}, "summary": {}, "seconds": {}}
    for m, w, pnl, sec in res:
        key = f"{m}|{w}"
        out["pnl"][key] = [int(round(v)) for v in pnl[D.first:]]
        out["summary"][key] = {"sel": {k: float(v) for k, v in summary(pnl, D.first, se).items()}, "hold": {k: float(v) for k, v in summary(pnl, se, D.D).items()}}
        out["seconds"][key] = round(sec, 1)
        print(key, out["summary"][key], round(sec, 1), flush=True)
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results/zoo.json").write_text(json.dumps(out, separators=(",", ":")))
