"""Five supply stacks joined by cables, solved together for every hour.

Each market has blocks of supply. A block has a size (GW), a cost (EUR/MWh) and a width, and produces size x s((price - cost) / width), where s rises
smoothly from 0 to 1. Blocks: every efficiency group of gas, coal, lignite and oil stations, nuclear and wind and solar farms that turn down at low
prices, and biomass. Heat-led gas plant, river hydro and most nuclear run whatever the price. Storage and reservoirs buy below and sell above the
balance price of their own day. Each cable carries power towards the higher price, up to its capacity.

Unknowns: five prices per hour and five storage balance prices per day. In every market supply + net imports = demand (Newton's method).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from numba import njit, prange

from build import COAL_EFF, GAS_EFF, LIG_EFF, Z

NG, NC, NL_ = len(GAS_EFF), len(COAL_EFF), len(LIG_EFF)
GB_EFF = np.array([.30, .34, .38, .41, .43, .45, .47, .49, .51, .53, .55])        # higher heating value, groups of the GB model
# links between the five: a, b, name
LINKS = [("GB", "FR"), ("GB", "BE"), ("GB", "NL"), ("FR", "BE"), ("FR", "DE"), ("BE", "DE"), ("BE", "NL"), ("NL", "DE")]
# links to the markets around them: market, neighbour, import GW, export GW (published ratings and usual day-ahead limits)
OUT = [("GB", "NO", None, None), ("GB", "DK_1", None, None), ("GB", "IE_SEM", None, None),
       ("FR", "ES", 2.8, 3.2), ("FR", "IT_NORD", 1.2, 4.2), ("FR", "CH", 1.3, 3.2),
       ("DE", "CH", 3.5, 2.0), ("DE", "AT", 4.9, 4.9), ("DE", "CZ", 1.8, 2.0), ("DE", "PL", 1.6, 1.8), ("DE", "DK_1", 2.5, 2.5), ("DE", "SE", 1.6, 1.5), ("DE", "NO", 1.4, 1.4),
       ("NL", "NO", .7, .7), ("NL", "DK_1", .7, .7)]
MARKETS = ["ES", "IT_NORD", "CH", "AT", "CZ", "PL", "DK_1", "NO", "SE", "IE_SEM"]
GBCAP = {"NO": "cap_GBNO", "DK_1": "cap_GBDK", "IE_SEM": "cap_GBIE"}

# name, start, low, high, how far it may move before the penalty bites (engineering prior)
PAR = [("heat_g", 1.0, .85, 1.2, .05), ("heat_c", 1.0, .85, 1.2, .05), ("add_g", 3., -10, 25, 4), ("add_c", 4., -10, 25, 5), ("add_l", 4., -25, 30, 8),
       ("wg", .06, .015, .25, .04), ("shape", 15., -20, 90, 15), ("gb_heat", 1.0, .85, 1.2, .05), ("gb_add", 4., -10, 25, 4),
       ("fl", .30, 0, .7, .1), ("fl_p", 12., -10, 60, 10), ("fl_w", 10., 3, 30, 5),
       ("ren1", .25, 0, .8, .1), ("ren2", .35, 0, .8, .1), ("lig_min", .22, 0, .6, .08), ("coal_min", .08, 0, .4, .04),
       ("ws", 14., 3, 60, 8), ("eta", .78, .6, .95, .05), ("sto", .8, .1, 1.5, .2), ("res", .8, 0, 1.2, .2),
       ("wi", 5., 1., 30, 3), ("wgb", 10., 2, 50, 6), ("we", 15., 3, 60, 8),
       ("av_DE_g", .72, .3, 1.1, .1), ("av_DE_c", .72, .3, 1.1, .08), ("av_DE_l", .80, .4, 1.05, .06), ("av_FR_g", .88, .4, 1.2, .08), ("av_BE_g", .85, .4, 1.3, .08),
       ("av_NL_g", .78, .3, 1.1, .08), ("av_NL_c", .78, .2, 1.1, .1), ("av_GB_g", .93, .6, 1.1, .05), ("av_oil", .35, 0, 1., .15),
       ("chp0_DE", 2.0, 0, 8, .8), ("chp1_DE", .30, 0, .9, .12), ("chp0_FR", .2, 0, 3, .2), ("chp1_FR", .10, 0, .4, .04),
       ("chp0_BE", .8, 0, 2.5, .3), ("chp1_BE", .03, 0, .2, .02), ("chp0_NL", 1.6, 0, 5, .5), ("chp1_NL", .10, 0, .5, .05),
       ("off_GB", .6, -3, 4, .8), ("off_FR", 0., -4, 4, .8), ("off_DE", 0., -6, 6, 1.5), ("off_BE", 0., -1.5, 1.5, .3), ("off_NL", 0., -2.5, 2.5, .6),
       ("nl_wind", 1.30, .9, 1.7, .12), ("nl_sun", 2.4, 1, 3.5, .3),
       ("gb_bio_c", 60., 0, 140, 25), ("gb_ren", .5, 0, .9, .15),
       ("c_FRBE", 2.5, .5, 7, .8), ("c_FRDE", 3.0, .5, 8, 1.), ("c_DEFR", 3.0, .5, 8, 1.), ("c_BENL", 2.2, .5, 7, .7), ("c_NLDE", 4.0, 1, 9, 1.),
       ("tight", 60., 0, 600, 60), ("tight0", .92, .6, 1.2, .06), ("ren2_c", -45., -90, -10, 12), ("fl_s", 0., -30, 40, 8), ("cap_s", 0., -.4, .5, .12),
       ("lg", .035, .004, .2, .02), ("lc", 60., 0, 250, 30),
       ] + [(f"d_{m}", 0., -40, 40, 6) for m in MARKETS]
NAMES = [p[0] for p in PAR]
START, LOW, HIGH, SCALE = (np.array([p[i] for p in PAR], float) for i in (1, 2, 3, 4))
K = 23
SIZE = np.array([28., 50., 54., 9.2, 13.])


# ---------------------------------------------------------------- markets around the five
def _outer_features(x, m):
    res = {k: x[f"{k}_load"] - x[f"{k}_wind"] - x[f"{k}_sun"] for k in ("DE", "FR")}
    if m == "CH":
        r = [res["DE"], res["FR"], x.o_IT_NORD_load - x.o_IT_NORD_solar, x.FR_nuc]
    elif m == "IE_SEM":
        r = [x.GB_demand - x.GB_wind, x.GB_wind]
    else:
        r = [x[f"o_{m}_load"], x[f"o_{m}_wind"], x[f"o_{m}_solar"]]
    h = x.index.tz_convert("Europe/Brussels").hour.values
    r = [np.asarray(v, float) for v in r]
    f = {"Fg": x.Fg.values, "Fc": x.Fc.values, "hdd": x.DE_hdd.values}
    tot = r[0] - r[1] - r[2] if len(r) == 3 else r[0]
    for i, v in enumerate(r + [tot]):
        f[f"r{i}"], f[f"rg{i}"] = v, v * x.Fg.values
    f["t2"], f["t2g"] = tot ** 2, tot ** 2 * x.Fg.values
    for k in (1, 2, 3):
        f[f"s{k}"], f[f"c{k}"] = np.sin(2 * np.pi * k * h / 24) * x.Fg.values, np.cos(2 * np.pi * k * h / 24) * x.Fg.values
    return np.column_stack(list(f.values()))


def outer(x, years):
    """Price of each surrounding market from its fundamentals, fitted on `years`."""
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    out = {"NO": x.lag_NO.values, "SE": x.lag_SE.values}
    tr = np.isin(x.index.year, years)
    for m in MARKETS:
        if m in out:
            continue
        F, y = _outer_features(x, m), x["O_" + m].values
        ok = tr & np.isfinite(y) & np.isfinite(F).all(1)
        r = make_pipeline(StandardScaler(), Ridge(30.)).fit(F[ok], y[ok])
        out[m] = np.full(len(x), np.nan)
        g = np.isfinite(F).all(1)
        out[m][g] = np.clip(r.predict(F[g]), -40, 900)
    return pd.DataFrame(out, x.index)[MARKETS]


# ---------------------------------------------------------------- blocks
NEED = ["GB_demand", "GB_wind", "GB_nuclear", "GB_hydro", "GB_F", "cap_GBFR", "cap_GBBE", "cap_GBNL", "FR_load", "FR_wind", "FR_sun", "FR_run", "FR_nuc", "FR_res", "DE_load", "DE_wind", "DE_sun",
        "DE_run", "BE_load", "BE_wind", "BE_sun", "NL_load", "NL_wind", "NL_sun", "GB_bio", "GB_ps", "GB_bat", "Fg", "Fc", "Fl"]


def ready(x, op):
    """Whole days with complete inputs."""
    ok = x[NEED].notna().all(axis=1).values & op.notna().all(axis=1).values
    full = pd.Series(ok, x.index).groupby(x.day.values).transform("min").values.astype(bool)
    return full


class Inputs:
    """Numpy copy of the table so that a change of parameters is cheap."""

    def __init__(self, x, op):
        self.x, self.n = x, len(x)
        self.v = {c: x[c].to_numpy(float) for c in x if c != "day" and x[c].dtype.kind in "fi"}
        self.op = op.to_numpy(float)
        d = x.day.values
        self.start = np.r_[np.flatnonzero(np.r_[True, d[1:] != d[:-1]]), len(x)]


def blocks(I, q, change=None):
    """A, C, W (hours x markets x blocks), fixed demand less fixed supply, storage size, link and outer capacities."""
    v, n = I.v, I.n
    P = dict(zip(NAMES, q))
    A, C, W = np.zeros((n, 5, K)), np.zeros((n, 5, K)), np.ones((n, 5, K))
    net, cs = np.empty((n, 5)), np.empty((n, 5))
    wind = {"GB": v["GB_wind"], "FR": v["FR_wind"], "DE": v["DE_wind"], "BE": v["BE_wind"], "NL": v["NL_wind"] * P["nl_wind"]}
    sun = {"GB": 0., "FR": v["FR_sun"], "DE": v["DE_sun"], "BE": v["BE_sun"], "NL": v["NL_sun"] * P["nl_sun"]}
    load = {"GB": v["GB_demand"], **{z: v[z + "_load"] for z in Z[1:]}}
    # shape: dearer when the residual load is above the mean of its day (start-up costs), cheaper below
    dev = np.empty((n, 5))
    ids = np.repeat(np.arange(len(I.start) - 1), np.diff(I.start))
    for i, z in enumerate(Z):
        r = (load[z] - wind[z] - sun[z]) / SIZE[i]
        dev[:, i] = r - (np.bincount(ids, r) / np.diff(I.start))[ids]
    # tightness: residual load against dispatchable plant, own market and the whole region in equal parts. Above a threshold every station asks for more
    season = np.cos(2 * np.pi * (I.x.index.dayofyear.values - 15) / 365.25)
    firm = [sum(v[f"GB_g{j}"] for j in range(len(GB_EFF))) + v["GB_coal"] + v["GB_bio"] + v["GB_nuclear"] + v["GB_ps"] + v["cap_GBFR"] + v["cap_GBBE"] + v["cap_GBNL"]]
    for z in Z[1:]:
        firm.append(sum(v[f"{z}_g{j}"] for j in range(NG)) * P[f"av_{z}_g"] + sum(v[f"{z}_c{j}"] for j in range(NC)) * .7 + sum(v[f"{z}_l{j}"] for j in range(NL_)) * .8 + v[z + "_nuc"] + v[z + "_run"]
                    + v[z + "_res"] * 2 + v[z + "_sto"] * .8)
    resid = [load[z] - wind[z] - sun[z] for z in Z]
    reg = sum(resid) / sum(firm)
    tight = [P["tight"] * np.maximum(.5 * (resid[i] / firm[i] + reg) - P["tight0"], 0) ** 2 * 100 for i in range(5)]
    # GB
    k = 0
    for j, e in enumerate(GB_EFF):
        A[:, 0, k] = v[f"GB_g{j}"] * P["av_GB_g"]
        c = v["GB_F"] / e * P["gb_heat"] + P["gb_add"]
        C[:, 0, k], W[:, 0, k] = c + P["shape"] * dev[:, 0] + tight[0], P["wg"] * c
        k += 1
    A[:, 0, k], C[:, 0, k], W[:, 0, k] = v["GB_coal"] * .8, v["Fc"] / .36 + 15 + P["shape"] * dev[:, 0], 10
    A[:, 0, k + 1], C[:, 0, k + 1], W[:, 0, k + 1] = v["GB_bio"] * .65, P["gb_bio_c"], 20
    ren = P["gb_ren"]
    A[:, 0, 21], C[:, 0, 21], W[:, 0, 21] = v["GB_wind"] * ren * .5, -1, 3
    A[:, 0, 22], C[:, 0, 22], W[:, 0, 22] = v["GB_wind"] * ren * .5, P["ren2_c"], 12
    net[:, 0] = v["GB_demand"] + P["off_GB"] - v["GB_nuclear"] - v["GB_hydro"] - v["GB_wind"] * (1 - ren) - np.minimum(v["GB_must"], 4) - v["GB_bio"] * .35
    cs[:, 0] = (v["GB_ps"] + .7 * v["GB_bat"]) * P["sto"]
    # continent
    chps = np.zeros((n, 5))
    for i, z in enumerate(Z[1:], 1):
        sh = P["shape"] * dev[:, i] + tight[i]
        chp = P["chp0_" + z] + P["chp1_" + z] * v[z + "_hdd"]
        inst = sum(v[f"{z}_g{j}"] for j in range(NG)) * P[f"av_{z}_g"]
        chp = np.minimum(chp, .8 * inst)
        left = P[f"av_{z}_g"] * (1 - chp / inst)
        for j, e in enumerate(GAS_EFF):
            c = v["Fg"] / e * P["heat_g"] + P["add_g"]
            A[:, i, j], C[:, i, j], W[:, i, j] = v[f"{z}_g{j}"] * left, c + sh, P["wg"] * c
        fixed = chps[:, i] = chp
        ac = P.get(f"av_{z}_c", .5)
        for j, e in enumerate(COAL_EFF):
            c = v["Fc"] / e * P["heat_c"] + P["add_c"]
            A[:, i, NG + j], C[:, i, NG + j], W[:, i, NG + j] = v[f"{z}_c{j}"] * ac * (1 - P["coal_min"]), c + sh, P["wg"] * c
            fixed = fixed + v[f"{z}_c{j}"] * ac * P["coal_min"]
        al, lm = P.get(f"av_{z}_l", .8), 0.
        for j, e in enumerate(LIG_EFF):
            c = v["Fl"] / e + P["add_l"]
            A[:, i, NG + NC + j], C[:, i, NG + NC + j], W[:, i, NG + NC + j] = v[f"{z}_l{j}"] * al * (1 - P["lig_min"]), c + sh, 1.6 * P["wg"] * c
            lm = lm + v[f"{z}_l{j}"] * al * P["lig_min"]
        A[:, i, 14], C[:, i, 14], W[:, i, 14] = lm, -25, 12
        A[:, i, 15], C[:, i, 15], W[:, i, 15] = v[z + "_oil"] * P["av_oil"], v["Fo"] / .36 + 20, 25
        A[:, i, 16], C[:, i, 16], W[:, i, 16] = v[z + "_nuc"] * P["fl"], P["fl_p"] + P["fl_s"] * season, P["fl_w"]
        r = wind[z] + sun[z]
        A[:, i, 21], C[:, i, 21], W[:, i, 21] = r * P["ren1"], -1, 3
        A[:, i, 22], C[:, i, 22], W[:, i, 22] = r * min(P["ren2"], 1 - P["ren1"]), P["ren2_c"], 15
        rest = 1 - P["ren1"] - min(P["ren2"], 1 - P["ren1"])
        res = v[z + "_res"]
        net[:, i] = load[z] + P["off_" + z] - fixed - r * rest - v[z + "_nuc"] * (1 - P["fl"]) - v[z + "_run"] - res
        cs[:, i] = v[z + "_sto"] * P["sto"] + P["res"] * np.minimum(res, np.maximum(8 - res, 0))
    m = len(LINKS)
    lk = np.empty((n, m, 2))                                                   # [0]: b to a, [1]: a to b
    for j, c in enumerate(("cap_GBFR", "cap_GBBE", "cap_GBNL")):
        lk[:, j, :] = v[c][:, None]
    lk[:, 3], lk[:, 4], lk[:, 5], lk[:, 6], lk[:, 7] = P["c_FRBE"], np.array([P["c_DEFR"], P["c_FRDE"]]), 1., P["c_BENL"], P["c_NLDE"]
    lk[:, [3, 4, 6, 7]] *= (1 + P["cap_s"] * season)[:, None, None]
    ox = np.empty((n, len(OUT), 3))                                            # import, export, price
    for j, (z, mk, a, b) in enumerate(OUT):
        ox[:, j, 0] = v[GBCAP[mk]] if a is None else a
        ox[:, j, 1] = v[GBCAP[mk]] if b is None else b
        ox[:, j, 2] = I.op[:, MARKETS.index(mk)] + P["d_" + mk]
    last = np.column_stack([np.full(5, P["lg"]) * SIZE, np.zeros(5)])
    top = np.maximum(v["Fg"] / GAS_EFF[0], v["Fo"] / .36) + P["lc"]
    d = dict(chp=chps, A=A, C=C, W=W, net=net, cs=cs, lk=lk, ox=ox, last=last[:, 0], top=top)
    if change:
        change(d, v, P)
    s = np.array([P["ws"], P["eta"], P["wi"], P["wgb"], P["we"]])
    return d, s


# ---------------------------------------------------------------- solution
LA = np.array([Z.index(a) for a, _ in LINKS])
LB = np.array([Z.index(b) for _, b in LINKS])
OZ = np.array([Z.index(o[0]) for o in OUT])


@njit(fastmath=True, inline="always")
def _tan(d, w, up, dn):
    """Flow towards the first market when its price is higher by d, and its slope."""
    y = np.tanh(d / w)
    c = up if d > 0 else dn
    return c * y, c * (1 - y * y) / w


@njit(fastmath=True)
def _excess(p, A, C, W, net, cs, lk, ox, last, top, pb, s, E, J, fl, fo):
    for a in range(5):
        for b in range(5):
            J[a, b] = 0.
        g, h = -net[a], 0.
        for k in range(A.shape[1]):
            if A[a, k] > 0:
                u = (p[a] - C[a, k]) / W[a, k]
                if u > 30:
                    g += A[a, k]
                elif u > -30:
                    y = 1 / (1 + np.exp(-u))
                    g += A[a, k] * y
                    h += A[a, k] * y * (1 - y) / W[a, k]
        y, dy = _tan(p[a] - pb[a], 2 * s[0], cs[a], cs[a])
        g += y
        h += dy
        u = (p[a] - top) / 25.                                                 # very expensive supply and demand that gives way
        if u > 30:
            g += last[a] * u
            h += last[a] / 25.
        elif u > -30:
            e = np.exp(u)
            g += last[a] * np.log1p(e)
            h += last[a] * e / (1 + e) / 25.
        u = -(p[a] + 90.) / 15.                                                # below -90 supply leaves quickly
        if u > -30:
            e = np.exp(min(u, 30.))
            g -= .1 * net.max() * np.log1p(e)
            h += .1 * net.max() * e / (1 + e) / 15.
        E[a] = g
        J[a, a] = h + 1e-4
    for j in range(len(LA)):
        a, b = LA[j], LB[j]
        y, dy = _tan(p[a] - p[b], s[3] if j < 3 else s[2], lk[j, 0], lk[j, 1])
        fl[j] = y
        E[a] += y
        E[b] -= y
        J[a, a] += dy
        J[b, b] += dy
        J[a, b] -= dy
        J[b, a] -= dy
    for j in range(len(OZ)):
        a = OZ[j]
        y, dy = _tan(p[a] - ox[j, 2], s[4], ox[j, 0], ox[j, 1])
        fo[j] = y
        E[a] += y
        J[a, a] += dy


@njit(fastmath=True)
def _solve5(J, E, dx):
    M = J.copy()
    for i in range(5):
        dx[i] = -E[i]
    for i in range(5):                                                          # diagonally dominant: no pivoting needed
        for r in range(i + 1, 5):
            f = M[r, i] / M[i, i]
            for c in range(i, 5):
                M[r, c] -= f * M[i, c]
            dx[r] -= f * dx[i]
    for i in range(4, -1, -1):
        for c in range(i + 1, 5):
            dx[i] -= M[i, c] * dx[c]
        dx[i] /= M[i, i]


@njit(parallel=True, fastmath=True)
def _clear(start, A, C, W, net, cs, lk, ox, last, top, s, rounds):
    n = len(net)
    P, FL, FO, PB, ERR = np.empty((n, 5)), np.empty((n, len(LA))), np.empty((n, len(OZ))), np.empty((n, 5)), np.empty(n)
    for i in prange(len(start) - 1):
        a, b = start[i], start[i + 1]
        E, J, dx, q, E2, J2 = np.empty(5), np.empty((5, 5)), np.empty(5), np.empty(5), np.empty(5), np.empty((5, 5))
        p = np.full((b - a, 5), top[a] * .35)
        pb = np.full(5, top[a] * .35)
        lo, hi = np.full(5, -150.), np.full(5, 3000.)
        for it in range(rounds):
            bal, der = np.zeros(5), np.zeros(5)
            for t in range(a, b):
                x = p[t - a]
                _excess(x, A[t], C[t], W[t], net[t], cs[t], lk[t], ox[t], last, top[t], pb, s, E, J, FL[t], FO[t])
                m = np.abs(E).sum()
                for _ in range(60):
                    if m < 2e-3:
                        break
                    _solve5(J, E, dx)
                    big = np.abs(dx).max()
                    f = 1. if big < 60 else 60 / big
                    for _h in range(7):
                        for z in range(5):
                            q[z] = x[z] + f * dx[z]
                        _excess(q, A[t], C[t], W[t], net[t], cs[t], lk[t], ox[t], last, top[t], pb, s, E2, J2, FL[t], FO[t])
                        m2 = np.abs(E2).sum()
                        if m2 < m:
                            break
                        f *= .5
                    x[:], E[:], J[:, :], m = q, E2, J2, m2
                ERR[t] = m
                for z in range(5):
                    y = np.tanh((x[z] - pb[z]) / (2 * s[0]))
                    bal[z] += y if y > 0 else y * s[1]
                    der[z] += (1 - y * y) / (2 * s[0]) * (1. if y > 0 else s[1])
            for z in range(5):
                PB[a:b, z] = pb[z]
            if np.abs(bal).max() < .012 * (b - a) or it == rounds - 1:
                break
            for z in range(5):
                if bal[z] > 0:
                    lo[z] = max(lo[z], pb[z] - 1)
                else:
                    hi[z] = min(hi[z], pb[z] + 1)
                st = bal[z] / max(der[z], .02 * (b - a) / s[0]) * 1.4
                pb[z] = min(max(pb[z] + min(max(st, -80), 80), lo[z] - 5), hi[z] + 5)
        for t in range(a, b):
            for z in range(5):
                P[t, z] = p[t - a, z]
    return P, FL, FO, PB, ERR


def clear(I, q, change=None, rounds=14):
    d, s = blocks(I, np.asarray(q, float), change)
    P, FL, FO, PB, ERR = _clear(I.start, d["A"], d["C"], d["W"], d["net"], d["cs"], d["lk"], d["ox"], d["last"], d["top"], s, rounds)
    return P, FL, FO, PB, ERR, d, s


def frame(I, r):
    """Prices, flows (towards the first market of the pair) and output by type."""
    P, FL, FO, PB, ERR, d, s = r
    o = pd.DataFrame(P, I.x.index, Z)
    for j, (a, b) in enumerate(LINKS):
        o[f"f_{a}{b}"] = FL[:, j]
    for j, k in enumerate(OUT):
        o[f"f_{k[0]}{k[1]}"] = FO[:, j]
    S = d["A"] / (1 + np.exp(np.clip(-(P[:, :, None] - d["C"]) / d["W"], -40, 40)))
    for i, z in enumerate(Z):
        if z == "GB":
            o["GB_gas"] = S[:, 0, :11].sum(1) + np.minimum(I.v["GB_must"], 4)
        else:
            o[f"{z}_gas"] = S[:, i, :NG].sum(1) + d["chp"][:, i]
            o[f"{z}_coal"], o[f"{z}_lignite"] = S[:, i, NG:NG + NC].sum(1), S[:, i, NG + NC:NG + NC + NL_].sum(1) + S[:, i, 14]
            o[f"{z}_oil"] = S[:, i, 15]
            o[f"{z}_flex"] = S[:, i, 16]
        o[f"{z}_sto"] = d["cs"][:, i] * np.tanh((P[:, i] - PB[:, i]) / (2 * s[0]))
        o[f"{z}_spare"] = (d["A"][:, i, :16] - S[:, i, :16]).sum(1)
    o["err"] = ERR
    return o


# ---------------------------------------------------------------- fit
FLOW = [("act_GBFR", ["f_GBFR"], 1.), ("act_GBBE", ["f_GBBE"], .4), ("act_GBNL", ["f_GBNL"], .4), ("act_FRCORE", ["f_FRBE", "f_FRDE"], 1.5), ("act_FRES", ["f_FRES"], 1.2), ("act_FRIT", ["f_FRIT_NORD"], 1.),
        ("act_FRCH", ["f_FRCH"], 1.), ("act_DENL", ["f_NLDE"], 1.5), ("act_DEAT", ["f_DEAT"], 1.5), ("act_DECH", ["f_DECH"], 1.5), ("act_DEDK_1", ["f_DEDK_1"], 1.), ("act_DEPL", ["f_DEPL"], .8), ("act_DECZ", ["f_DECZ"], .8),
        ("act_GBNO", ["f_GBNO"], .7), ("act_GBDK", ["f_GBDK_1"], .7), ("act_GBIE", ["f_GBIE_SEM"], .6), ("act_DENO_2", ["f_DENO"], .7)]
COL = {f"f_{a}{b}": ("L", j, 1.) for j, (a, b) in enumerate(LINKS)} | {f"f_{k[0]}{k[1]}": ("O", j, 1.) for j, k in enumerate(OUT)}
SIGN = {"act_DENL": -1.}                                                       # stored towards the Netherlands
DAILY = [a for a, _, _ in FLOW if a.startswith("act_DE")]


def sample(x, op, days, seed):
    d = np.unique(x.day.values)
    pick = d if len(d) <= days else np.sort(np.random.default_rng(seed).choice(d, days, replace=False))
    m = np.isin(x.day.values, pick)
    return Inputs(x[m], op[m])


def fit(x, op, q0=None, days=90, seed=0, prior=.03, flow=.3, fixed=(), verbose=0, nfev=14):
    """Soft absolute error of the five prices, in units of the day's gas cost, plus flow errors, plus a pull towards the engineering values."""
    from scipy.optimize import least_squares
    I = sample(x, op, days, seed)
    act = np.column_stack([I.v["P_" + z] for z in Z])
    scale = (I.v["Fg"] / .5 * .15)[:, None]
    ids = np.repeat(np.arange(len(I.start) - 1), np.diff(I.start))
    m = I.n
    free = np.array([n not in fixed for n in NAMES])
    base = START if q0 is None else np.asarray(q0, float)
    kp = np.sqrt(m * 5 * prior / free.sum())

    def soft(e):
        return np.sign(e) * np.sqrt(2 * (np.sqrt(1 + e * e) - 1))

    def f(z):
        q = base.copy()
        q[free] = base[free] + z * SCALE[free]
        P, FL, FO, *_ = clear(I, q, rounds=9)
        r = [np.nan_to_num(soft((P - act) / scale)).ravel()]
        for a, cols, s in FLOW:
            y = sum((FL if COL[c][0] == "L" else FO)[:, COL[c][1]] for c in cols)
            t = I.v[a] * SIGN.get(a, 1.)
            if a in DAILY:
                n = np.diff(I.start)
                y, t = np.bincount(ids, y) / n, np.bincount(ids, t) / n
                r.append(np.nan_to_num(soft((y - t) / s)) * np.sqrt(flow * 24))
            else:
                r.append(np.nan_to_num(soft((y - t) / s)) * np.sqrt(flow))
        return np.concatenate(r + [kp * z])
    lo, hi = (LOW - base)[free] / SCALE[free], (HIGH - base)[free] / SCALE[free]
    r = least_squares(f, np.clip(np.zeros(free.sum()), lo + 1e-6, hi - 1e-6), bounds=(lo, hi), diff_step=2e-2, max_nfev=nfev, verbose=verbose)
    q = base.copy()
    q[free] = base[free] + r.x * SCALE[free]
    return q
