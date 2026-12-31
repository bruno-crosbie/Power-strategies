"""Day-ahead model of the UK gas balance. Each part is a ridge regression on what was known at 16:15 on D-1, refitted at the start of each quarter on all
earlier days, with the average of its last known errors carried forward.

  demand     homes and small firms by region (weather index), metered firms by region, power stations (weather engine), industry on the main network, Ireland
  supply     UK fields and Norway: last known flows, their recent average, season
  call       demand less UK fields and Norway. LNG, storage and the continental pipelines cover it, and share it by fitted responses
"""
from pathlib import Path

import holidays
import numpy as np
import pandas as pd

from build import FIXED, LDZ, LNG

ROOT = Path(__file__).resolve().parent
UK = holidays.UK(subdiv="England", years=range(2021, 2029))
WEATHER = [ROOT / "data" / "history2_noon.parquet", Path("/mnt/project-files/weather/history2_noon.parquet")]


def ridge(X, y, lam=1.0, w=None):
    m, s = X.mean(), X.std().replace(0, 1)
    Z = ((X - m) / s).values
    w = np.ones(len(y)) if w is None else w
    b0 = np.average(y, weights=w)
    A = Z * w[:, None]
    zc = np.average(Z, axis=0, weights=w)
    b = np.linalg.solve(A.T @ (Z - zc) + lam * np.eye(Z.shape[1]), A.T @ (y - b0))
    return lambda Q: b0 + (((Q - m) / s).values - zc) @ b


def quarters(start, end):
    q = pd.date_range(pd.Timestamp(start).to_period("Q").start_time, end, freq="QS")
    return [(max(a, pd.Timestamp(start)), min(a + pd.offsets.QuarterBegin(startingMonth=1) - pd.Timedelta(days=1), pd.Timestamp(end))) for a in q]


def rolling(X, y, start, end, lam=1.0, half_life=None, known=2, carry=(0.0, 7), post=None, Xp=None, anchor=None):
    """Quarterly refits. Returns the forecast for each day from start. carry = (weight, days) of the recent known errors added back.
    Xp: inputs as forecast on D-1, used in place of X when predicting. anchor: last known value."""
    Xp = X if Xp is None else Xp
    if anchor is not None:                               # model the change from the last known value, so a heavy penalty means "no change"
        return anchor[start:end] + rolling(X, y - anchor, start, end, lam, half_life, known, carry, post, Xp)
    raw = pd.Series(np.nan, y.index)
    ok = X.notna().all(axis=1) & y.notna()
    first = y.index[0] + pd.Timedelta(days=330)
    for a, b in quarters(first, end):
        tr = ok & (y.index <= a - pd.Timedelta(days=known))
        if tr.sum() < 200:
            continue
        w = None if half_life is None else 0.5 ** ((a - y.index[tr]).days.values / half_life)
        f = ridge(X[tr], y[tr].values, lam, w)
        te = Xp.notna().all(axis=1) & (y.index >= a) & (y.index <= b)
        raw[te] = f(Xp[te])
    err = (y - raw).shift(known).rolling(carry[1], min_periods=3).mean().fillna(0)
    out = raw + carry[0] * err
    if post is not None:
        out = post(out)
    return out[start:end]


def calendar(ix):
    d = pd.DataFrame(index=ix)
    for k in range(6):
        d[f"wd{k}"] = (ix.dayofweek == k).astype(float)
    d["hol"] = [float(x in UK) for x in ix]
    md = ix.strftime("%m%d").astype(int)
    d["xmas"] = ((md >= 1224) | (md <= 102)).astype(float)
    th = 2 * np.pi * ix.dayofyear / 365.25
    for k in (1, 2):
        d[f"s{k}"], d[f"c{k}"] = np.sin(k * th), np.cos(k * th)
    return d


def gas_day_mean(x):
    """Hourly or half-hourly UTC series to gas-day average (05:00 to 05:00 local time)."""
    ix = x.index.tz_convert("Europe/London") - pd.Timedelta(hours=5)
    n = x.groupby(ix.tz_localize(None).floor("D"))
    return n.mean().where(n.count() >= 0.9 * n.count().median())


def power_inputs(ix):
    f = next(p for p in WEATHER if p.exists())
    h = pd.read_parquet(f)
    d = pd.DataFrame({k: gas_day_mean(h[f"{k}_p"]) for k in ("wind", "solar", "demand", "residual")}) / 1000
    d["residual_max"] = (h.residual_p / 1000).groupby((h.index.tz_convert("Europe/London") - pd.Timedelta(hours=5)).tz_localize(None).floor("D")).max()
    return d.reindex(ix)


def fuels(ix):
    """Average GW by fuel per gas day (metered, known up to D-1)."""
    f = pd.read_parquet(ROOT / "data" / "raw" / "fuel.parquet")
    f = f.pivot_table(index="t", columns="fuel", values="mw", aggfunc="last")
    d = pd.DataFrame({c: gas_day_mean(f[c]) for c in f}) / 1000
    d["imports"] = d[[c for c in d if c.startswith("INT")]].sum(axis=1)
    return d.reindex(ix)


def nw_t(X, y, lags=7):
    """OLS with Newey-West errors. X includes the constant. Returns coefficients and t values."""
    X, y = np.asarray(X, float), np.asarray(y, float)
    b = np.linalg.lstsq(X, y, rcond=None)[0]
    u = X * (y - X @ b)[:, None]
    S = u.T @ u
    for k in range(1, lags + 1):
        g = u[k:].T @ u[:-k]
        S += (1 - k / (lags + 1)) * (g + g.T)
    P = np.linalg.pinv(X.T @ X)
    return b, b / np.sqrt(np.diag(P @ S @ P))
