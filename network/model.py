"""Network model: how much must be switched off north of each boundary, which units are switched off, and what it costs.

Scotland and northern England are a chain. Power flows south through B2, B4, B5, B6, B7 and B7a in turn, so a unit switched off in the far north relieves
every boundary south of it, and a unit in South Scotland relieves only B6 and beyond.

  need at boundary k   = expected value of max(0, slope x (flow_k - limit_k) + margin_k + error), error normal with width sigma_k
  switched off         = the cheapest set of units that meets every need, found exactly by working from the northernmost boundary to the southernmost
  cost                 = payments to the units switched off + replacement energy bought in the south
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import ndtr

BOUNDS = ["B2", "B4", "B5", "B6", "B7", "B7a"]
BIAS = 0.5                                                            # weight on the average error, so that totals are right as well as single half-hours
TYPES = ["wind", "gas", "hyd", "ps", "bat", "bio", "nuc"]


def excess(flow, limit, slope, margin, sigma):
    """Expected MW to remove when the published flow has a normal error. margin: MW kept below the limit. slope < 1: extreme published flows are partly error."""
    z = (slope * (flow - limit) + margin) / sigma
    return sigma * (z * ndtr(z) + np.exp(-z * z / 2) / np.sqrt(2 * np.pi))


def needs(t, par):
    """MW that must be switched off north of each boundary (columns B2 to B7a), before nesting."""
    out = np.zeros((len(t), len(BOUNDS)))
    for i, b in enumerate(BOUNDS):
        f, l = t["flow_" + b].to_numpy(float), t["lim_" + b].to_numpy(float)
        x = excess(f, l, par["slope"], par["margin"][i], par["sigma"][i])
        out[:, i] = np.where(np.isfinite(x) & (l < 9999), x, 0)
    return out


def total(need, par=None):
    """MW switched off in all: the largest need, because one MW in the far north counts at every boundary south of it."""
    return need.max(1)


def fit(t, y, start=None, upto=6):
    """Fit slope, margins and error widths by least absolute error on the MW switched off north of each boundary.

    y: half-hours x boundaries, actual MW switched off north of each boundary. The first four are fitted, B7 and B7a share the values of B6
    because nearly all of what is switched off for them sits in Scotland."""
    y = np.asarray(y, float)
    ok = np.isfinite(y).all(1) & t[["flow_B2", "flow_B6", "lim_B6"]].notna().all(axis=1).to_numpy()
    t, y = t[ok][::4], y[ok][::4]                                   # every second hour is enough for ten numbers

    def unpack(v):
        return {"slope": v[0], "margin": [1000 * x for x in v[1:5]] + [1000 * v[5]] * 2, "sigma": list(np.exp(v[6:10])) + [np.exp(v[9])] * 2}

    def loss(v):
        n = np.maximum.accumulate(needs(t, unpack(v)), 1)            # north of k at least the largest need up to k
        tot = n[:, -1]
        e = tot - y[:, 3]
        return np.abs(e).mean() + BIAS * abs(e.mean()) + 0.25 * np.abs(n[:, 0] - y[:, 0]).mean() + 0.25 * np.abs(n[:, 1] - y[:, 1]).mean() + 15 * np.abs(v[1:6] - 0.3).sum()

    v0 = np.r_[0.9, [0.3] * 5, np.log([400, 500, 500, 800])] if start is None else start
    r = minimize(loss, v0, method="Powell", bounds=[(0.4, 1.3)] + [(-1.5, 2.0)] * 5 + [(np.log(100), np.log(2000))] * 4, options={"maxiter": 6, "ftol": 1e-3, "xtol": 1e-3})
    p = unpack(r.x)
    p["v"], p["loss"] = r.x, r.fun
    return p


def dispatch(need, avail, price, zone):
    """Cheapest way to meet nested needs for one half-hour.

    need: MW by boundary; avail: MW by unit; price: what the operator pays per MWh switched off (negative when the unit pays back); zone: unit zone.
    Boundary k can only be relieved by units with zone <= k. Working outward from the north and always taking the cheapest unit left is optimal for a chain."""
    x, order = np.zeros(len(avail)), np.argsort(price, kind="stable")
    done = 0.0
    for k, n in enumerate(need):
        gap = n - x[zone <= k].sum()
        if gap <= 0:
            continue
        for i in order:
            if zone[i] <= k and avail[i] > x[i]:
                q = min(gap, avail[i] - x[i])
                x[i] += q
                gap -= q
                if gap <= 1e-6:
                    break
        done += max(gap, 0)
    return x, done                                                    # done = MW that could not be found


def dispatch_many(need, avail, price, zone):
    """The same for many half-hours at once. need: T x K, avail and price: T x U."""
    T, U = avail.shape
    x, short = np.zeros((T, U)), np.zeros(T)
    order = np.argsort(price, axis=1, kind="stable")
    for k in range(need.shape[1]):
        inside = zone <= k
        gap = np.maximum(need[:, k] - x[:, inside].sum(1), 0)
        left = np.where(inside[None, :], avail - x, 0)
        s = np.take_along_axis(left, order, 1)
        before = np.cumsum(s, 1) - s
        q = np.clip(gap[:, None] - before, 0, s)
        add = np.zeros_like(x)
        np.put_along_axis(add, order, q, 1)
        x += add
        short += gap - q.sum(1)
    return x, short
