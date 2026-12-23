"""Price curve: expected N2EX base and peak price of each of the next 20 delivery days, refitted every month.

One ridge regression per group of days ahead. The target is the day's price minus the mean of the last seven known days,
divided by the 28-day price level so that 2022 does not dominate. Longer horizons are regularised more strongly and mixed
with a simple mean of recent prices, because little is known about them. All choices were made on 2022-23 only.

  python v2/curve.py     walk-forward views of the public, market maker's and trader's curves -> v2/data/views.parquet
"""
from __future__ import annotations

import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent; DATA = ROOT / "data"
GROUPS = [(1, 1), (2, 2), (3, 4), (5, 7), (8, 10), (11, 14), (15, 20)]           # days ahead
PLANT = ["demand", "margin", "nuclear", "gas", "links"]
CAL = ["sat", "sun", "mon", "fri", "yr_sin", "yr_cos"]
SMALL = ["last", "m28", "dow_gap", *CAL, "ahead"]


def inputs(d: pd.DataFrame, c: str) -> tuple[pd.DataFrame, np.ndarray]:
    level = d[c + "_28"].clip(lower=40).to_numpy(); x = pd.DataFrame(index=d.index); ref = d[c + "_7"]
    for n, v in (("last", d[c + "_last"] - ref), ("m28", d[c + "_28"] - ref), ("dow_gap", d[c + "_dow"] - ref), ("mid", d.mid_24 - d.da_24),
                 ("mid4", d.mid_4 - d.da_4), ("sip", d.sip_24 - d.da_24), ("mid_level", d.mid_24 - ref)): x[n] = v / level
    for k in PLANT: x[k] = d[k] - d[k + "_7"]
    x["wind"] = (d.wind - d.wind_7).fillna(0.0); x["wind_next"] = d.wind_next - d.wind_7
    x["wind_7"], x["margin_7"], x["margin_abs"] = d.wind_7, d.margin_7, d.margin
    for k in CAL: x[k] = d[k]
    x["ahead"] = d.ahead; return x, level


class Curve:
    def __init__(self, near=300.0, far=1000.0, half_life=None, use=None): self.near, self.far, self.half_life, self.use = near, far, half_life, use

    def _z(self, x, mu, sd): return np.c_[np.ones(len(x)), np.clip(np.nan_to_num((x.to_numpy(float) - mu) / sd), -3, 3)]

    def fit(self, past: pd.DataFrame):
        """past: rows whose delivery day already has a price."""
        self.m = {}
        for c in ("base", "peak"):
            d = past[past[c].notna()]; x, level = inputs(d, c); x = x[self.use] if self.use else x
            y = np.clip((d[c] - d[c + "_7"]).to_numpy() / level, -1.2, 1.2); a = d.ahead.to_numpy(); age = (d.day.max() - d.day).dt.days.to_numpy()
            w = 0.5 ** (age / self.half_life) if self.half_life else np.ones(len(d))
            for lo, hi in GROUPS:
                k = (a >= lo - (lo > 4)) & (a <= hi + (lo > 4)); X = x[k].to_numpy(float); mu, sd = np.nanmean(X, 0), np.nanstd(X, 0) + 1e-9; Z = self._z(x[k], mu, sd)
                pen = (self.near if hi <= 4 else self.far) * k.sum() / 1000 * np.eye(Z.shape[1]); pen[0, 0] = 0; A = Z * w[k][:, None]
                self.m[c, lo] = mu, sd, np.linalg.solve(A.T @ Z + pen, A.T @ y[k])
        return self

    def predict(self, d: pd.DataFrame) -> pd.DataFrame:
        out = pd.DataFrame(index=d.index, columns=["base", "peak"], dtype=float); a = d.ahead.to_numpy()
        for c in out:
            x, level = inputs(d, c); x = x[self.use] if self.use else x; p = np.full(len(d), np.nan)
            for lo, hi in GROUPS:
                k = (a >= lo) & (a <= hi); mu, sd, b = self.m[c, lo]
                if k.any(): p[k] = self._z(x[k], mu, sd) @ b
            ref = d[c + "_7"].to_numpy(); simple = 0.7 * ref + 0.3 * d[c + "_28"].to_numpy(); own = np.where(a > 10, 0.5, 1.0)
            out[c] = own * (ref + level * p) + (1 - own) * simple
        return out


PLAYERS = {"public": dict(near=1000.0, far=3000.0, use=SMALL), "maker": {}, "trader": dict(near=100.0, far=3000.0, half_life=365)}


def month(a):
    d, m0 = a; te = d[(d.today >= m0) & (d.today < m0 + pd.offsets.MonthBegin(1))]; past = d[d.day <= m0 - pd.Timedelta(days=1)]
    out = te[["clock", "today", "hour", "day", "ahead", "base", "peak"]].rename(columns={"base": "base_true", "peak": "peak_true"})
    for n, k in PLAYERS.items():
        p = Curve(**k).fit(past).predict(te.drop(columns=["base", "peak"])); out[f"{n}_base"], out[f"{n}_peak"] = p.base.round(2), p.peak.round(2)
    return out


def views(d: pd.DataFrame, first="2021-11-01") -> pd.DataFrame:
    d = d[~d.settled]
    with ProcessPoolExecutor() as ex: return pd.concat(ex.map(month, [(d, m) for m in pd.date_range(first, d.today.max(), freq="MS")]), ignore_index=True)


if __name__ == "__main__":
    v = views(pd.read_parquet(DATA / "state.parquet")); v.to_parquet(DATA / "views.parquet"); print(v.shape)
