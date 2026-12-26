"""The supply stack. For every period it finds the price at which supply meets demand.

  supply(p) = must-run gas + nuclear + hydro
            + wind       x share still running at price p (subsidised farms stop once the price is negative)
            + biomass    x share running
            + gas units  in 11 efficiency groups, cost = (gas + carbon) / efficiency + adder
            + coal       (to September 2024)
            + imports    each cable flows towards the higher price, up to its available capacity
            + storage    pumped storage and batteries: buy below the day's own balance price, sell above it, energy in = energy out / efficiency
            + a last block of very expensive supply
  price     = clearing price + scarcity premium that grows as spare capacity shrinks

Every step is smooth, so a small change of input gives a small change of price and the 26 parameters can be fitted.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from numba import njit, prange

from build import CABLES, EFF, MARKETS

ING = len(EFF)
CAB = list(CABLES)
MK = np.array([MARKETS.index(CABLES[c]) for c in CAB])
COLS = ["demand", "wind", "nuclear", "hydro", "F", "must", "bio", "coal", "ps", "bat"] + [f"g{j}" for j in range(ING)] + CAB + [f"p_{m}" for m in MARKETS]

# name, start, low, high, how far it may move from the start before the penalty bites (engineering prior)
PAR = [("heat", 1.00, .80, 1.25, .08),          # multiplies every unit's gas use
       ("adder", 4.0, -10, 25, 4),              # GBP/MWh on top of fuel
       ("wg", .06, .015, .30, .05),             # width of each gas step, share of its cost
       ("shape", 3.0, -5, 25, 4),               # extra GBP/MWh asked per 10 GW above the day's mean, and given up below it (start-up costs)
       ("off", .8, -3, 4, .8),                  # station load, losses and unmetered plant, GW
       ("must", 1.0, .2, 2.5, .5),              # must-run gas, multiple of the always-on units
       ("avail", .93, .70, 1.05, .05),          # share of declared gas capacity that is really offered
       ("bio_c", 60., 0, 140, 25), ("bio_w", 20., 4, 60, 10), ("bio_min", .35, 0, .9, .2),
       ("d_FR", 3., -40, 40, 8), ("d_BE", 3., -40, 40, 8), ("d_NL", 3., -40, 40, 8), ("d_NO", 3., -60, 60, 12), ("d_DK", 3., -40, 40, 8), ("d_IE", 0., -60, 60, 12),
       ("wi", 12., 3, 60, 8),                   # GBP/MWh over which a cable turns
       ("ps", .8, 0, 1.2, .2), ("bat", .7, 0, 2.5, .4), ("ws", 14., 3, 60, 10), ("eta", .80, .6, .95, .05),
       ("sc", 200., 0, 3000, 300), ("sb", 1.5, .4, 6, .7),   # scarcity premium GBP/MWh at zero spare, and GW over which it fades
       ("cfd", .30, 0, .9, .15), ("ro", .45, 0, .9, .15), ("eur", 1.0, .9, 1.1, .03)]
NAMES = [p[0] for p in PAR]
START, LOW, HIGH, SCALE = (np.array([p[i] for p in PAR], float) for i in (1, 2, 3, 4))
P = {n: i for i, n in enumerate(NAMES)}


@njit(fastmath=True, inline="always")
def sg(x):
    return 1. / (1. + np.exp(-x)) if x > -40 else 0.


@njit(fastmath=True)
def _supply(p, r, q, heat, pbar, dev, parts):
    """GW supplied at price p. r: one input row, q: parameters. If parts is given, the amounts by type are stored in it."""
    F, G0, C0, M0 = r[4], 10, 10 + ING, 10 + ING + len(MK)
    wind = r[1] / 1e3 * (1 - q[23] * sg((-1. - p) / 3.) - min(q[24], 1 - q[23]) * sg((-55. - p) / 10.))
    must = min(r[5] / 1e3 * q[5], 4.)
    bio = r[6] / 1e3 * (q[9] + (1 - q[9]) * sg((p - q[7]) / q[8]))
    gas, spare = 0., 0.
    for j in range(ING):
        a = r[G0 + j] / 1e3 * q[6]
        c = F * heat[j] * q[0] + q[1]
        x = a * sg((p - c - q[3] * dev) / (q[2] * c))
        gas += x
        spare += a - x
    coal = r[7] / 1e3 * .8 * sg((p - (.8 * F + 25.)) / 8.)
    imp = 0.
    for k in range(len(MK)):
        a = r[C0 + k] / 1e3
        m = MK[k]
        x = a * (2 * sg((p - r[M0 + m] * q[25] - q[10 + m]) / q[16]) - 1)
        imp += x
        spare += .5 * (a - x)
    cs = r[8] / 1e3 * q[17] + r[9] / 1e3 * q[18]
    sto = cs * (2 * sg((p - pbar) / q[19]) - 1)
    spare += .5 * (cs - sto)
    z = (p - 1.15 * F * heat[0] * q[0] - 40.) / 25.
    last = .25 * (np.log1p(np.exp(z)) if z < 30 else z)                       # GW, rises by 1 GW per 100 GBP
    if parts is not None:
        parts[0], parts[1], parts[2], parts[3], parts[4], parts[5], parts[6], parts[7] = wind, must + gas, bio, coal, imp, sto, last, spare
    return r[2] / 1e3 + r[3] / 1e3 + wind + must + bio + gas + coal + imp + sto + last, spare


@njit(fastmath=True)
def _root(r, q, heat, pbar, dev, lo, hi):
    d = r[0] / 1e3 + q[4]
    for _ in range(26):
        m = .5 * (lo + hi)
        if _supply(m, r, q, heat, pbar, dev, None)[0] < d:
            lo = m
        else:
            hi = m
    return .5 * (lo + hi)


@njit(parallel=True, fastmath=True)
def _clear(X, start, q, heat, full):
    n = len(X)
    price, spare, slope, parts, pb = np.empty(n), np.empty(n), np.empty(n), np.zeros((n, 8)), np.empty(n)
    for i in prange(len(start) - 1):
        a, b = start[i], start[i + 1]
        m = b - a
        res = np.empty(m)
        for t in range(m):
            res[t] = (X[a + t, 0] - X[a + t, 1]) / 1e4
        mean = res.mean()
        p = np.empty(m)
        for t in range(m):
            p[t] = X[a + t, 4] / .5
        pbar = p.mean()
        lo, hi = -150., 3000.
        # balance price of storage: raise it if storage sells more than it can recharge
        plo, phi = -100., 2500.
        for it in range(14):
            w = 1e9 if it == 0 else (60. if it < 4 else 25.)
            bal = 0.
            der = 0.
            for t in range(m):
                r = X[a + t]
                l, h = max(lo, p[t] - w), min(hi, p[t] + w)
                p[t] = _root(r, q, heat, pbar, res[t] - mean, l, h)
                if p[t] - l < 1e-3 * w or h - p[t] < 1e-3 * w:
                    p[t] = _root(r, q, heat, pbar, res[t] - mean, lo, hi)
                s = 2 * sg((p[t] - pbar) / q[19]) - 1
                bal += s if s > 0 else s * q[20]
                der += .5 * (1 - s * s) / q[19] * (1. if s > 0 else q[20])
            if bal > 0:
                plo = pbar
            else:
                phi = pbar
            if abs(bal) < .01 * m:
                break
            step = pbar + bal / max(der, 1e-6) * 1.3
            pbar = step if plo < step < phi else .5 * (plo + phi)
        for t in range(m):
            r = X[a + t]
            _, sp = _supply(p[t], r, q, heat, pbar, res[t] - mean, parts[a + t])
            price[a + t] = p[t] + q[21] * np.exp(-sp / q[22])
            spare[a + t] = sp
            pb[a + t] = pbar
            if full:
                e = 2.
                u = _supply(p[t] + e, r, q, heat, pbar, res[t] - mean, None)[0]
                v = _supply(p[t] - e, r, q, heat, pbar, res[t] - mean, None)[0]
                slope[a + t] = 2 * e / max(u - v, 1e-3)
    return price, spare, slope, parts, pb


def arrays(x):
    """Rows with complete inputs, and where each day starts."""
    ok = x[COLS].notna().all(axis=1).values
    y = x[ok]
    d = y.day.values
    s = np.flatnonzero(np.r_[True, d[1:] != d[:-1]])
    return y, y[COLS].to_numpy(float), np.r_[s, len(y)]


def clear(x, q, full=True):
    y, X, s = arrays(x)
    price, spare, slope, parts, pb = _clear(X, s, np.asarray(q, float), 1 / EFF, full)
    out = pd.DataFrame(parts, y.index, ["wind", "gas", "biomass", "coal", "imports", "storage", "last", "_"]).drop(columns="_")
    out.insert(0, "price", price)
    out["spare"], out["slope"], out["pbar"] = spare, slope, pb
    return out


QTY = {"gas": (1, ("ccgt", "ocgt")), "biomass": (2, ("biomass_out",)), "imports": (4, ("imports",))}


def fit(x, target, q0=None, days=240, seed=0, prior=.02, qty=.0, verbose=0):
    """qty > 0 also asks the stack to get gas, biomass and import volumes right (GW errors, weight qty). Least absolute-type fit of the price, in units of the day's gas cost so that 2022 does not drown the rest, with a pull towards the start values."""
    from scipy.optimize import least_squares
    y, X, s = arrays(x[x[target].notna()])
    n = len(s) - 1
    pick = np.arange(n) if n <= days else np.sort(np.random.default_rng(seed).choice(n, days, replace=False))
    rows = np.concatenate([np.arange(s[i], s[i + 1]) for i in pick])
    st = np.r_[0, np.cumsum([s[i + 1] - s[i] for i in pick])]
    XX, act = X[rows], y[target].to_numpy(float)[rows]
    scale = XX[:, 4] / .5
    heat = 1 / EFF
    k = np.sqrt(len(rows) * prior)
    vol = {j: y[list(c)].sum(axis=1).to_numpy(float)[rows] / 1e3 for j, c in QTY.values()} if qty else {}
    z0 = (np.asarray(START if q0 is None else q0) - START) / SCALE
    zp = z0.copy()                                                           # the pull is towards wherever the fit starts from

    def f(z):
        q = START + z * SCALE
        o = _clear(XX, st, q, heat, False)
        p = o[0]
        e = (p - act) / scale / .20
        e = np.sign(e) * np.sqrt(2 * (np.sqrt(1 + e * e) - 1))                 # soft L1
        v = [np.sqrt(qty) * (o[3][:, j] - a) for j, a in vol.items()]
        return np.concatenate([e, k * (z - zp) / np.sqrt(len(z))] + v)
    lo, hi = (LOW - START) / SCALE, (HIGH - START) / SCALE
    r = least_squares(f, np.clip(z0, lo + 1e-6, hi - 1e-6), bounds=(lo, hi), diff_step=1e-3, max_nfev=25, x_scale=1., verbose=verbose)
    return START + r.x * SCALE
