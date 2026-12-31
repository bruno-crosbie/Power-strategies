"""Within-day forecast, 2 to 12 hours ahead. It starts from the newest day-ahead blend that was public, then uses the operator's newest forecast
and the misses of the last hours: a wind miss fades over about half a day, so recent misses say a lot about the next few hours.

Known at hour t minus k: operator forecasts published by then, and outturn of hours that ended at least one hour earlier.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import market
from model import JOBS, QS, SET, _wq

LEADS = (2, 3, 4, 6, 8, 12)
H = pd.Timedelta(hours=1)


def series(o, key, idx, ok):
    """A day x slot array as an hourly series, local-day hours only."""
    x = o[key] if key else o
    return pd.Series(np.asarray(x)[ok], index=idx[ok.ravel()]).groupby(level=0).last()


def newest(noon, today, t, k, ready):
    """The blend from today's 00Z runs once public (`ready` UTC hour), otherwise yesterday's 12:00 blend."""
    if today is None:
        return noon, np.zeros(len(t), bool)
    made = (t - k * H)
    use = ((made.hour + made.minute / 60 >= ready) & (made.normalize() == t.normalize())) & np.isfinite(today)
    return np.where(use, today, noon), use


def fit(y, base, op, k, unit, hl=60, lam=.2, extra=None, lag=48, W0=None):
    """Correction to `base` from: operator minus base, the last two known misses of base, the miss of the operator, and any extra inputs.
    Decaying ridge, refitted once a day on hours at least `lag` old. Returns forecast and expected size of error. With W0 nothing is fitted."""
    n = len(y)
    back = lambda x, a: np.r_[np.full(a, np.nan), x[:-a]]
    s = k + 1
    e = (y - base) / unit
    F = [(op - base) / unit, back(e, s), back(e, s + 1), back(e, s + 3), back((y - op) / unit, s)] + (extra or [])
    F = np.stack(F + [np.ones(n)], 1)
    if W0 is not None:
        return base + np.where(np.isfinite(F).all(1), np.nan_to_num(F) @ np.asarray(W0), np.nan) * unit, np.full(n, np.nan), W0
    good = np.isfinite(F).all(1) & np.isfinite(e)
    G, K = np.where(good[:, None], F, 0), F.shape[1]
    r = np.where(good, e, 0)
    dec, A, b, P, S = .5 ** (1 / hl), np.zeros((K, K)), np.zeros(K), np.full(n, np.nan), np.full(n, np.nan)
    An, bn = np.zeros((K, K)), np.zeros(K)
    M = np.abs(F)
    M[:, 1] = np.abs(F[:, 1] - F[:, 2])
    R = np.diag(np.r_[np.full(K - 1, lam), 1e-3])
    W = None
    for a in range(0, n, 24):
        q0, q1 = max(0, a - lag), max(0, a + 24 - lag)
        old = slice(max(0, q0), q1)
        if q1 > 0:
            A, b = A * dec + G[old].T @ G[old], b * dec + G[old].T @ r[old]
            c = np.isfinite(P[old]) & np.isfinite(e[old])
            if c.any():
                m = M[old][c]
                An, bn = An * dec + m.T @ m, bn * dec + m.T @ np.abs(e[old][c] - P[old][c])
        if A[-1, -1] > 600:
            W = np.linalg.solve(A + R, b)
            P[a:a + 24] = np.where(np.isfinite(F[a:a + 24]).all(1), np.nan_to_num(F[a:a + 24]) @ W, np.nan)
            if An[-1, -1] > 600:
                S[a:a + 24] = np.clip(np.nan_to_num(M[a:a + 24]) @ np.linalg.solve(An + np.diag(np.r_[np.full(K - 1, 5.), .1]), bn), .004, None)
    return base + P * unit, S * unit, W


def bands(y, p, S, win=180, lag=48):
    """Range from the last `win` days of error / expected size, refreshed daily."""
    r, Q = (y - p) / S, np.full((len(y), len(QS)), np.nan)
    for a in range(0, len(y), 24):
        x = r[max(0, a - lag - win * 24):max(0, a - lag)]
        x = x[np.isfinite(x)]
        if len(x) > 1000:
            Q[a:a + 24] = _wq(x, np.ones(len(x)), QS)
    return p[:, None] + Q * S[:, None]


def sharpen(t, p, y, unit, X, start=300, lag=48, trees=None):
    """What the ridge leaves out: small trees on its past misses, refitted monthly on hours at least two days old.
    Returns the forecast and the newest trees as text. With `trees` nothing is fitted."""
    from lightgbm import Booster, LGBMRegressor
    e, X = (y - p) / unit, np.stack(np.broadcast_arrays(*X), 1).astype("f4")
    if trees is not None:
        return p + Booster(model_str=trees).predict(X) * unit, trees
    out, good, text = p.copy(), np.isfinite(e), None
    for m in pd.date_range(t[0].replace(day=1).normalize(), t[-1], freq="MS"):
        old, now = (t < m - pd.Timedelta(hours=lag)) & good, (t >= m) & (t < m + pd.offsets.MonthBegin(1)) & np.isfinite(p)
        if old.sum() < start * 24 or not now.any():
            continue
        f = LGBMRegressor(n_estimators=200, learning_rate=.03, num_leaves=15, min_child_samples=200, subsample=.5, subsample_freq=1, colsample_bytree=.5,
                          objective="l1", verbose=-1, n_jobs=JOBS, random_state=0).fit(X[old], e[old])
        out[now] = p[now] + f.predict(X[now]) * unit[now]
        text = f.booster_.model_to_string()
    return out, text


def run(h, noon, today, leads=LEADS, hl=120, ready=9, declared=None, regions=None, vint=None, fitted=None):
    """With `declared` (farms' own final notifications, hour x farm) and `regions` (a region number per farm) this is version 2: it also uses
    what farms declared for the hour that starts now, recent solar misses for demand, and trees. noon and today then need "solar" too.
    `vint`: operator forecasts with publish times, read from disk if left out. `fitted`: parameters saved by an earlier run (quick.py), no fitting.
    h: hourly table. noon / today: dict target -> series of blends. Returns {lead: {target: frame}}."""
    t = h.index
    vint = vint or {"wind": market.load("windfor"), "demand": market.load("ndf")}
    out = {}
    late = lambda x, a: np.r_[np.full(a, np.nan), x[:-a]]
    if declared is not None:
        pn = declared.reindex(t)
        total = pn.sum(axis=1, min_count=20).values
        area = [np.nansum(pn.values[:, regions == j], 1) for j in range(regions.max() + 1)]
        local = t.tz_convert("Europe/London")
    for k in leads:
        out[k] = {}
        op = {"wind": market.as_of_lead(vint["wind"], t, k).values}
        nd = vint["demand"]
        half = pd.DataFrame({"a": market.as_of_lead(nd, t, k).values, "b": market.as_of_lead(nd, t + H / 2, k + .5).values})
        op["demand"] = half.mean(axis=1).values
        for name in ("wind", "demand"):
            unit = h.wind_cap.values if name == "wind" else np.full(len(t), 30000.)
            base, used = newest(noon[name].reindex(t).values, None if today is None else today[name].reindex(t).values, t, k, ready)
            y = h[name].values
            extra, X = None, None
            if declared is not None:
                b, e = base / unit, (y - base) / unit
                X = [(op[name] - base) / unit, *[late(e, k + a) for a in (1, 2, 3, 4, 6)], np.r_[np.nan, np.diff(b)], np.r_[-np.diff(b), np.nan], b - late(b, k), local.hour.values, t.dayofyear.values]
                if name == "wind":
                    d = (total - base) / unit
                    extra = [late(d, k), late(d, k + 1)]
                    X += extra + [(late(a, k) - late(a, k + 2)) / unit for a in area]
                else:
                    sun = noon["solar"].reindex(t).values
                    d = np.nan_to_num((h.solar.values - sun) / unit)
                    extra = [late(d, k + 1), late(d, k + 2)]
                    X += extra + [sun / unit, late(e, 48), late(e, 168), late((y - op[name]) / unit, k + 1), (local.dayofweek.values >= 5) * 1.]
            fix, text = (fitted or {}).get(name, {}), None
            p, S, w = fit(y, base, op[name], k, unit, hl, extra=extra, W0=fix.get("ridge"))
            if X is not None:
                p, text = sharpen(t, p, y, unit, [p / unit, *X], trees=fix.get("trees"))
            if name == "wind":
                p = np.clip(p, 0, unit * (1 if declared is None else 1.1))
            q = np.clip(bands(y, p, S), 0, None)
            out[k][name] = dict(y=y, op=op[name], base=base, p=p, miss=S, q=q, weights=w, trees=text)
        a, b = out[k]["demand"], out[k]["wind"]
        p = a["p"] - b["p"]
        S = np.sqrt(a["miss"] ** 2 + b["miss"] ** 2)
        out[k]["residual"] = dict(y=a["y"] - b["y"], op=a["op"] - b["op"], base=a["base"] - b["base"], p=p, miss=S, q=bands(a["y"] - b["y"], p, S), weights=None)
    return out
