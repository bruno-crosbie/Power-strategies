"""Each weather model's wind at every metered farm, and sunshine and temperature at 32 points, on the daily grid of model.py.

A power curve fitted to each farm's own meter was tried here and dropped: it gave no gain (RULES2.md)."""
from __future__ import annotations

import numpy as np
import pandas as pd

import detail
import weather
from farms import SUN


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
