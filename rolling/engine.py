"""Rolling (walk-forward) ridge engine. Same algorithm as docs/lab/js/rolling.js, used to check it.

The model's memory is one table of daily sufficient statistics: for each day, sum of [1,x][1,x]' and [1,x]*y.
Any training window, with or without exponential decay, is then a difference of two cumulative sums,
so a refit costs O(k^3) whatever the window length.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from build_dataset import FEATURES

ROOT = Path(__file__).resolve().parent
FEATS = [f for f, _, _ in FEATURES]
SEL_START, SEL_END = pd.Timestamp("2021-09-01", tz="UTC"), pd.Timestamp("2024-01-01", tz="UTC")


@dataclass
class Cfg:
    window: int = 90          # training window, days
    halflife: float = 0       # exponential decay half-life, days (0 = none)
    alpha: float = 0.1        # ridge penalty on standardised features
    every: int = 7            # retrain interval, days
    gap: int = 1              # days left out between the training window and the first traded day
    clip: float = 100.0       # clip |SIP - MID| in training targets, £/MWh
    theta: float = 5.0        # trade only when |predicted spread| >= theta, £/MWh
    full: float = 20.0        # full size at this predicted spread, £/MWh
    mw: float = 50.0          # position limit
    cost: float = 1.0         # £/MWh traded
    xclip: float = 3.0        # clip each input to mean +/- xclip * std of its training window (0 = off)
    feats: tuple = tuple(range(len(FEATS)))


class Data:
    def __init__(self, df: pd.DataFrame | None = None):
        df = pd.read_parquet(ROOT / "data/dataset.parquet") if df is None else df
        self.start = df.start
        self.X = df[FEATS].to_numpy(float)
        self.s = df.spread.to_numpy(float)
        self.ok = np.isfinite(self.X).all(1) & np.isfinite(self.s)
        day0 = df.start.iloc[0].normalize()
        self.day = ((df.start - day0) // pd.Timedelta(days=1)).to_numpy()
        self.D = int(self.day.max()) + 1
        self.days = pd.date_range(day0, periods=self.D, freq="D")
        self.first = int((SEL_START - day0) / pd.Timedelta(days=1))
        self.row0 = np.searchsorted(self.day, np.arange(self.D + 1))   # rows of day d: row0[d]:row0[d+1]
        self._stats = {}

    def stats(self, clip, feats):
        key = (clip, feats)
        if key not in self._stats:
            f = list(feats)
            Z = np.column_stack([np.ones(len(self.s)), self.X[:, f]])
            Z[~self.ok] = 0
            y = np.where(self.ok, np.clip(self.s, -clip, clip), 0)
            A = np.zeros((self.D, len(f) + 1, len(f) + 1)); b = np.zeros((self.D, len(f) + 1))
            for d in range(self.D):
                a, e = self.row0[d], self.row0[d + 1]
                A[d] = Z[a:e].T @ Z[a:e]; b[d] = Z[a:e].T @ y[a:e]
            self._stats[key] = (A, b)
        return self._stats[key]


def run(data: Data, c: Cfg):
    """Walk-forward backtest. Returns daily P&L (from SEL_START) and the coefficients of every refit."""
    A, b = data.stats(c.clip, tuple(c.feats))
    lam = 0.5 ** (1 / c.halflife) if c.halflife > 0 else 1.0
    EA = np.zeros_like(A); Eb = np.zeros_like(b)
    accA = np.zeros(A.shape[1:]); accb = np.zeros(b.shape[1:])
    for d in range(data.D):
        accA = lam * accA + A[d]; accb = lam * accb + b[d]; EA[d] = accA; Eb[d] = accb
    def window(a, e):  # days [a, e)
        if e <= 0: return None, None
        WA, Wb = EA[e - 1].copy(), Eb[e - 1].copy()
        if a > 0: WA -= lam ** (e - a) * EA[a - 1]; Wb -= lam ** (e - a) * Eb[a - 1]
        return WA, Wb
    f = list(c.feats); k = len(f)
    pnl = np.zeros(data.D); pos_all = np.zeros(len(data.s)); fits = []
    for r in range(data.first, data.D, c.every):
        WA, Wb = window(max(0, r - c.gap - c.window), r - c.gap)
        n = WA[0, 0]
        if n < 4 * k + 8: continue   # same minimum as the browser engine
        mu = WA[0, 1:] / n; ybar = Wb[0] / n
        C = WA[1:, 1:] / n - np.outer(mu, mu); cy = Wb[1:] / n - mu * ybar
        sd = np.sqrt(np.maximum(np.diag(C), 1e-12))
        R = C / np.outer(sd, sd); rv = cy / sd
        bs = np.linalg.solve(R + c.alpha * np.eye(k), rv)
        beta = bs / sd; b0 = ybar - mu @ beta
        fits.append((r, b0, bs, beta, mu, sd))
        a, e = data.row0[r], data.row0[min(data.D, r + c.every)]
        Xb = data.X[a:e][:, f]; ok = data.ok[a:e]
        Xb = np.nan_to_num(Xb)
        if c.xclip > 0: Xb = np.clip(Xb, mu - c.xclip * sd, mu + c.xclip * sd)
        pred = b0 + Xb @ beta
        mag = np.abs(pred)
        pos = np.where(ok & (mag >= c.theta), np.sign(pred) * c.mw * np.minimum(1, mag / c.full), 0)
        pos_all[a:e] = pos
        p = pos * 0.5 * np.nan_to_num(data.s[a:e]) - c.cost * np.abs(pos) * 0.5
        np.add.at(pnl, data.day[a:e] - 0, p)
    return pnl, pos_all, fits


def adaptive(P, first, lookback=180, score="sharpe", rule="leader", margin=0.25, eta=2.0, every=30):
    """Same rule as E.adaptive in docs/lab/js/rolling-engine.js. P: candidates x days daily P&L.
    On decision days the score of each candidate uses days [d-1-lookback, d-1)."""
    C, D = P.shape
    c1 = np.concatenate([np.zeros((C, 1)), np.cumsum(P, 1)], 1); c2 = np.concatenate([np.zeros((C, 1)), np.cumsum(P * P, 1)], 1)
    w = np.full(C, 1 / C); cur = -1; out = np.zeros(D); choice = np.full(D, -1); switches = []
    for d in range(first, D):
        e = d - 1; a = max(first, e - lookback)
        if (d - first) % every == 0 and e - a >= min(lookback, 5):
            n = e - a; s1 = c1[:, e] - c1[:, a]; s2 = c2[:, e] - c2[:, a]
            if score == "sharpe":
                m = s1 / n; v = np.maximum(0, (s2 - n * m * m) / max(1, n - 1)); sc = np.where(v > 0, m / np.sqrt(np.where(v > 0, v, 1)) * np.sqrt(365), 0)
            else: sc = s1 / n
            mean = sc.mean(); sd = sc.std() or 1.0; best = int(np.argmax(sc))
            if rule == "hedge":
                z = eta * (sc - mean) / sd; w = np.exp(z - z.max()); w /= w.sum()
                if best != cur: switches.append((d, cur, best)); cur = best
            elif cur < 0 or (sc[best] - sc[cur]) / sd > margin:
                if best != cur: switches.append((d, cur, best))
                cur = best; w = np.zeros(C); w[cur] = 1
        out[d] = w @ P[:, d]; choice[d] = cur
    return out, choice, switches


def summary(pnl, a, e):
    x = pnl[a:e]
    cum = np.cumsum(x); dd = (cum - np.maximum.accumulate(np.maximum(cum, 0))).min()
    sh = x.mean() / x.std(ddof=1) * np.sqrt(365) if x.std() > 0 else 0
    return dict(pnl=round(x.sum()), sharpe=round(sh, 2), dd=round(dd))


if __name__ == "__main__":
    import time
    D = Data(); sel_end = int((SEL_END - D.days[0].tz_localize("UTC") if D.days[0].tzinfo is None else SEL_END - D.days[0]) / pd.Timedelta(days=1))
    print("days", D.D, "first", D.first, "sel_end", sel_end)
    t = time.time()
    for w in (7, 14, 30, 60, 90, 180, 365, 730, 2000):
        pnl, _, _ = run(D, Cfg(window=w))
        print(w, summary(pnl, D.first, sel_end), summary(pnl, sel_end, D.D))
    print("t", time.time() - t)
