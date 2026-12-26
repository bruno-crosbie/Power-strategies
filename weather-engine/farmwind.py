"""GB wind built up from farms: each weather model's wind at each metered farm is turned into that farm's output, then added up.

A farm's output is a sum, with weights >= 0, of five power curves shifted along the speed axis. The weights are refitted every week on the
farm's own meter plus accepted reductions, so they follow new turbines, wakes and outages. Meter data is used 10 days after delivery.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import detail
import model
import weather
from farms import FARMS, SUN

SHIFT = np.array([.72, .86, 1., 1.16, 1.36])
METER_LAG = 10
NODES, WEIGHTS = np.polynomial.hermite_e.hermegauss(5)
WEIGHTS = WEIGHTS / WEIGHTS.sum()


def load(name, days, lag=0, hour=0, folder=None, first=0):
    """Forecast for each delivery day from the run at `hour` on day D-1-lag, on the 26 hourly slots of model.py."""
    step, last = detail.STEP.get(name, 1), detail.LAST
    H = np.arange(23, 49) + 24 * lag - hour
    lead = np.arange(first, last + 1, step)
    n, out = len(days), {}
    for a, d in enumerate(days):
        f = detail.OUT / name / f"{d - pd.Timedelta(days=1 + lag):%Y-%m-%d}T{hour:02d}.npz"
        if not f.exists():
            continue
        z = np.load(f)
        L = z["v"].shape[0]
        ll = lead[:L]
        i = np.clip(np.searchsorted(ll, H, side="right") - 1, 0, L - 2)
        w = ((H - ll[i]) / (ll[i + 1] - ll[i])).clip(0, 1)
        k = np.clip(np.searchsorted(ll, H, side="right"), 0, L - 1)
        miss = (H < ll[0]) | (H > ll[-1])
        for c in z.files:
            x = z[c]
            if c == "p":
                x = np.where(x == 255, np.nan, x / 250.).astype("f4")
                v = x[:, i] * (1 - w)[None, :, None] + x[:, i + 1] * w[None, :, None]
                v[:, miss] = np.nan
            elif c in ("sw", "sw_sd"):
                x = x.astype("f4")
                if name == "gefs" and c == "sw":
                    even = x[2::2]
                    x[2::2] = np.clip(2 * even - x[1::2][:len(even)], 0, None)
                if name == "gfs":
                    r = ((np.arange(L) - 1) % 6 + 1)[:, None]
                    x = np.where(r > 1, np.clip(r * x - (r - 1) * np.roll(x, 1, 0), 0, None), x)
                v = (x[i] + x[i + 1]) / 2000 if name == "ukv" else x[k] / 1000        # the Met Office gives the value on the hour, the others a mean over the step
                v[miss] = np.nan
            elif c == "dir":
                x = x.astype("f4")
                s, q = np.sin(x), np.cos(x)
                v = np.arctan2(s[i] * (1 - w)[:, None] + s[i + 1] * w[:, None], q[i] * (1 - w)[:, None] + q[i + 1] * w[:, None])
                v[miss] = np.nan
            else:
                x = x.astype("f4")
                v = x[i] * (1 - w)[:, None] + x[i + 1] * w[:, None]
                v[miss] = np.nan
            if c not in out:
                out[c] = np.full((n, *v.shape), np.nan, "f4")
            if out[c].shape[1:] == v.shape:
                out[c][a] = v
    if out and name != "ukv":
        out["sw"] = hourly_sun(out["sw"], days, step)
    return out


def hourly_sun(rad, days, k):
    if k == 1:
        return rad
    old = weather.SOLAR
    try:
        weather.SOLAR = SUN
        return weather._hourly(rad, days, k)
    finally:
        weather.SOLAR = old


def basis(v, sd=None):
    """Expected power at five shifted curves, for a speed v with spread sd: (..., 5)."""
    sd = np.zeros_like(v) if sd is None else sd
    return np.stack([sum(w * weather.power_curve(np.clip(np.nan_to_num(v + z * sd), 0, None) * s) for z, w in zip(NODES, WEIGHTS)) for s in SHIFT], -1).astype("f4")


def farm_output(v, sd, Y, ok, hl=60, lam=8., every=7, start=30):
    """v, sd: day x slot x farm. Y: farm output, MW. Returns the forecast of each farm, MW, from weights known at the time."""
    n, h, m = v.shape
    R = np.diag([lam] * 5 + [.1])
    P, dec = np.full((n, h, m), np.nan, "f4"), .5 ** (1 / hl)
    for j in range(m):
        if not np.isfinite(Y[..., j]).any():
            P[..., j] = np.where(np.isfinite(v[..., j]), 0, np.nan)
            continue
        X = basis(v[..., j], None if sd is None else sd[..., j]).astype("f8")
        X = np.concatenate([X, np.ones((n, h, 1))], 2)                          # misses in wind speed flatten the fit, so it needs a floor
        good, y = np.isfinite(v[..., j]), Y[..., j]
        use = ok & good & np.isfinite(y)
        z = np.where(use[..., None], X, 0)
        A, b, c = np.einsum("dhi,dhj->dij", z, z), np.einsum("dhi,dh->di", z, np.where(use, y, 0)), use.sum(1)
        a0, b0, c0, w, top = np.zeros((6, 6)), np.zeros(6), 0., None, 0.
        for d in range(n):
            q = d - METER_LAG
            if q >= 0 and (model.FREEZE is None or q <= model.FREEZE):
                a0, b0, c0 = a0 * dec + A[q], b0 * dec + b[q], c0 * dec + c[q]
                if use[q].any():
                    top = max(top * .5 ** (1 / 365), y[q, use[q]].max())
            if (d % every == 0 or w is None) and c0 > 24 * 7:
                w = _nn(a0 + R, b0 + R @ np.r_[np.full(5, top * .2), 0.])
            P[d, :, j] = np.where(good[d], X[d] @ w if w is not None else 0., np.nan)
    return P


def _nn(A, b):
    from scipy.optimize import nnls
    L = np.linalg.cholesky(A)
    return nnls(L.T, np.linalg.solve(L, b))[0]


def farm_table(days, ok, idx):
    import units
    y = units.load()
    y[y.abs() > 3000] = np.nan
    return y.reindex(idx)[list(FARMS)].values.reshape(*ok.shape, len(FARMS)).astype("f8")


def names():
    return list(FARMS)


RUN = {"ukv": 3}                                                                # hour of the run used, 00Z unless listed


def features(name, days, lag=0):
    """The inputs of model.run, read at every farm and at 32 points for sunshine. Lag -1 is the run of the same day."""
    f = load(name, days, lag, RUN.get(name, 0), first=3 if name == "ukv" else 0)
    if not f:
        return None
    if name == "ukv" and lag == -1:                                             # the 03Z run starts at 06Z: the hours before come from yesterday
        g = load(name, days, 0, 3, first=3)
        f = {c: np.where(np.isfinite(f[c]), f[c], np.where(np.isfinite(f["v"]).any((1, 2))[:, None, None], g[c], np.nan)) for c in f}
    p = f["p"] if "p" in f else np.where(np.isfinite(f["v"]), weather.power_curve(np.nan_to_num(f["v"])), np.nan)[:, None]
    return {"pw": p.astype("f4"), "temp": f["t"], "rad": f["sw"], "rad_sd": f.get("sw_sd", np.zeros_like(f["sw"]))}
