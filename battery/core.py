"""Dispatch engine: dynamic programme over state of charge for a price-taking battery.

The same algorithm is implemented in docs/battery/js/engine.js so the page can solve in the browser;
test_engine.py checks that both give the same answer.

Units: MW, MWh, £/MWh, £/MW/h. Half-hour steps. `net` is export positive.
A block is a 4-hour response window. In each block one ancillary basket is held:
  response  low (DC, DM or DR low) and/or high (DC, DM or DR high), each at 0, 50, 75 or 100% of power
  reserve   one family (quick, balancing or slow), positive and/or negative, at 0, 50, 75 or 100% of power
Response and reserve are not combined within a block (NESO quick reserve service summary v5.0 does not allow the split).
Low/positive products reserve export headroom and stored energy; high/negative products reserve import headroom and empty space.
"""
from __future__ import annotations

import numpy as np
from numba import njit

RESPONSE = ["DCL", "DCH", "DML", "DMH", "DRL", "DRH"]
RESERVE = ["PQR", "NQR", "PBR", "NBR", "PSR", "NSR"]
PRODUCTS = RESPONSE + RESERVE
DURATION = {"DC": .25, "DM": .5, "DR": 1.0, "PQ": .5, "NQ": .5, "PB": .5, "NB": .5, "PS": .5, "NS": .5}   # h of energy held
LEVELS = (0.5, 0.75, 1.0)
NS = 61                              # state-of-charge grid points
ACT = np.linspace(-1, 1, 17)         # power levels tried each half-hour
PEN = 400.0                          # £/MWh per half-hour of missing contracted energy (planning penalty)


def menu():
    """All baskets as (12 product quantities in per-unit of power). Basket 0 is empty."""
    rows = [np.zeros(12)]
    def add(lo, hi):
        for a in (None, *lo):
            for x in LEVELS if a is not None else (0,):
                for b in (None, *hi):
                    for y in LEVELS if b is not None else (0,):
                        if a is None and b is None:
                            continue
                        r = np.zeros(12)
                        if a is not None:
                            r[a] = x
                        if b is not None:
                            r[b] = y
                        rows.append(r)
    add((0, 2, 4), (1, 3, 5))
    for f in (6, 8, 10):
        add((f,), (f + 1,))
    return np.array(rows)


MENU = menu()
_dur = np.array([DURATION[p[:2]] for p in PRODUCTS])
_low = np.array([1.0 if p[-1] == "L" or p[0] == "P" else 0.0 for p in PRODUCTS])
M_LOW = MENU @ _low                                   # export headroom held, pu
M_HIGH = MENU @ (1 - _low)                            # import headroom held, pu
M_ELOW = MENU @ (_low * _dur)                         # energy held for delivery, MWh per MW
M_EHIGH = MENU @ ((1 - _low) * _dur)


BUFFER = .04                         # share of the battery kept spare on each side of a contract's energy requirement


def bounds(P, E, eta):
    """Energy requirements used in planning: the contract's requirement plus the buffer (0 where nothing is held)."""
    return M_ELOW + (M_ELOW > 0) * BUFFER * E / P * eta, M_EHIGH + (M_EHIGH > 0) * BUFFER * E / P / eta


def feasible(P, E, eta, room=.14):
    """Baskets whose two energy requirements leave at least `room` of the battery free to move in."""
    return E - M_EHIGH * P * eta - M_ELOW * P / eta >= room * E


@njit(cache=True, fastmath=True)
def _interp(V, x):
    i = int(x)
    if i >= len(V) - 1:
        return V[len(V) - 1]
    f = x - i
    return V[i] * (1 - f) + V[i + 1] * f


@njit(cache=True, fastmath=True)
def step(V, price, q, cost, P, E, eta, wear, lo, hi, smin, smax, drift, pen, out, act):
    """One half-hour backwards. V: value at end of the step on the grid. q: position already sold (MW, export +).
    Trade (net - q) at price, paying `cost` £/MWh on the traded volume. drift: MWh change from response delivery."""
    n = len(V)
    ds = E / (n - 1)
    a0, a1 = -(P - hi), P - lo
    for i in range(n):
        s = i * ds
        best, ba = -1e18, 0.0
        for k in range(19):
            if k < 17:
                a = (-1 + k / 8) * P
            elif k == 17:                              # discharge exactly to the floor
                a = (s + drift - smin) * eta * 2
            else:                                      # charge exactly to the ceiling
                a = -(smax - s - drift) / eta * 2
            if a < a0 - 1e-9 or a > a1 + 1e-9:
                continue
            s2 = s + drift - (a / eta if a > 0 else a * eta) * .5
            if s2 < -1e-9 or s2 > E + 1e-9:
                if a != 0:
                    continue
                s2 = min(max(s2, 0.0), E)              # idle and full/empty: response energy is lost
            tr = a - q
            v = (tr * price - abs(tr) * cost) * .5 - (wear * a * .5 if a > 0 else 0.0) + _interp(V, s2 / ds)
            if s2 < smin - 1e-9:
                v -= pen * (smin - s2)
            elif s2 > smax + 1e-9:
                v -= pen * (s2 - smax)
            if v > best:
                best, ba = v, a
        out[i] = best
        act[i] = ba


@njit(cache=True)
def plan(price, q, blk, nb, rev, dr, cost, P, E, eta, wear, lam, m_low, m_high, m_el, m_eh, allowed):
    """Joint wholesale and ancillary plan for a day.
    price[t], q[t]; blk[t] block index; rev[b, m] expected basket income (£) for the block; dr[t, m] response drift (MWh).
    lam: £/MWh value of energy left at the end. Returns value V0[s], cont[b, m, s] (value before basket income) and choices."""
    T, M, n = len(price), len(m_low), NS
    ds = E / (n - 1)
    V = np.empty(n)
    for i in range(n):
        V[i] = lam * i * ds * eta
    cont = np.full((nb, M, n), -1e18)
    A = np.empty(n)
    act = np.empty(n)
    pick = np.zeros((nb, n), np.int64)
    ends = np.zeros(nb + 1, np.int64)
    for t in range(T):
        ends[blk[t] + 1] = t + 1
    for b in range(nb - 1, -1, -1):
        best = np.full(n, -1e18)
        for m in range(M):
            if not allowed[m]:
                continue
            W = V.copy()
            lo, hi = m_low[m] * P, m_high[m] * P
            smin, smax = m_el[m] * P / eta, E - m_eh[m] * P * eta
            if smin > smax:
                smin = smax = (smin + smax) / 2
            for t in range(ends[b + 1] - 1, ends[b] - 1, -1):
                step(W, price[t], q[t], cost, P, E, eta, wear, lo, hi, smin, smax, dr[t, m], PEN, A, act)
                W[:] = A
            for i in range(n):
                x = W[i]
                s = i * ds
                if s < smin:                           # contract starts at the block boundary: energy must be there
                    x -= PEN * (smin - s)
                elif s > smax:
                    x -= PEN * (s - smax)
                cont[b, m, i] = x
                if x + rev[b, m] > best[i]:
                    best[i] = x + rev[b, m]
                    pick[b, i] = m
        V = best
    return V, cont, pick


@njit(cache=True)
def follow(price, q, blk, nb, sel, dr, cost, P, E, eta, wear, lam, m_low, m_high, m_el, m_eh, s0):
    """Schedule for given baskets sel[b] from state s0 with prices taken as certain. Returns net[t], soc[t+1]."""
    T, n = len(price), NS
    ds = E / (n - 1)
    Vs = np.empty((T + 1, n))
    for i in range(n):
        Vs[T, i] = lam * i * ds * eta
    act = np.empty(n)
    for t in range(T - 1, -1, -1):
        m = sel[blk[t]]
        smin, smax = m_el[m] * P / eta, E - m_eh[m] * P * eta
        if smin > smax:
            smin = smax = (smin + smax) / 2
        step(Vs[t + 1], price[t], q[t], cost, P, E, eta, wear, m_low[m] * P, m_high[m] * P, smin, smax, dr[t, m], PEN, Vs[t], act)
        if t > 0 and sel[blk[t - 1]] != m:             # next contract's energy must be in place at the hand-over
            for i in range(n):
                s = i * ds
                Vs[t, i] -= PEN * (max(smin - s, 0.0) + max(s - smax, 0.0))
    net, soc = np.zeros(T), np.zeros(T + 1)
    soc[0] = s0
    for t in range(T):
        m = sel[blk[t]]
        net[t], soc[t + 1] = act_at(Vs[t + 1], soc[t], price[t], q[t], cost, P, E, eta, wear, m_low[m] * P, m_high[m] * P,
                                    m_el[m] * P / eta, E - m_eh[m] * P * eta, dr[t, m])
    return net, soc


@njit(cache=True)
def act_at(V, s, price, q, cost, P, E, eta, wear, lo, hi, smin, smax, drift):
    """Best action from an exact state of charge, given the value function at the end of the step."""
    if smin > smax:
        smin = smax = (smin + smax) / 2
    ds = E / (len(V) - 1)
    best, ba, bs = -1e18, 0.0, s
    for k in range(35):
        if k < 33:
            a = (-1 + k / 16) * P
        elif k == 33:
            a = (s + drift - smin) * eta * 2
        else:
            a = -(smax - s - drift) / eta * 2
        if a < -(P - hi) - 1e-9 or a > P - lo + 1e-9:
            continue
        s2 = s + drift - (a / eta if a > 0 else a * eta) * .5
        if s2 < -1e-9 or s2 > E + 1e-9:
            if a != 0:
                continue
            s2 = min(max(s2, 0.0), E)
        tr = a - q
        v = (tr * price - abs(tr) * cost) * .5 - (wear * a * .5 if a > 0 else 0.0) + _interp(V, max(s2, 0.0) / ds)
        v -= PEN * (max(smin - s2, 0.0) + max(s2 - smax, 0.0))
        if v > best:
            best, ba, bs = v, a, s2
    return ba, bs


@njit(cache=True)
def run_day(fc, real, q, blk, sel, dr_exp, dr_real, cost, P, E, eta, wear, lam, m_low, m_high, m_el, m_eh, s0,
            bo_f, bo_p, bb_f, bb_p, m_el0, m_eh0):
    """Intraday stage. fc[t, k]: forecast of the intraday price for half-hour k made with data available at the decision for t.
    The battery re-plans before every half-hour, trades at the realised price real[t] and then receives any balancing
    acceptance: a share bo_f/bb_f of spare export/import headroom at price bo_p/bb_p, taken only if better than the
    value of the stored energy. Returns per half-hour: net schedule, balancing MWh and £, state of charge, energy shortfall flags."""
    T, n = len(real), NS
    ds = E / (n - 1)
    net, bm, bmgbp = np.zeros(T), np.zeros(T), np.zeros(T)
    soc = np.zeros(T + 1)
    short = np.zeros((T, 2))
    soc[0] = s0
    V, A, act = np.empty(n), np.empty(n), np.empty(n)
    for t in range(T):
        for i in range(n):
            V[i] = lam * i * ds * eta
        for k in range(T - 1, t, -1):
            m = sel[blk[k]]
            smin, smax = m_el[m] * P / eta, E - m_eh[m] * P * eta
            if smin > smax:
                smin = smax = (smin + smax) / 2
            step(V, fc[t, k], q[k], cost, P, E, eta, wear, m_low[m] * P, m_high[m] * P, smin, smax, dr_exp[k, m], PEN, A, act)
            V[:] = A
            if sel[blk[k - 1]] != m:
                for i in range(n):
                    s = i * ds
                    V[i] -= PEN * (max(smin - s, 0.0) + max(s - smax, 0.0))
        m = sel[blk[t]]
        lo, hi = m_low[m] * P, m_high[m] * P
        smin, smax = m_el[m] * P / eta, E - m_eh[m] * P * eta
        a, s2 = act_at(V, soc[t], fc[t, t], q[t], cost, P, E, eta, wear, lo, hi, smin, smax, dr_exp[t, m])
        s2 += dr_real[t, m] - dr_exp[t, m]                                        # response delivered as frequency happened
        s2 = min(max(s2, 0.0), E)
        net[t] = a
        # balancing acceptances
        h = .05
        up = (_interp(V, min(s2 + h, E) / ds) - _interp(V, max(s2 - h, 0.0) / ds)) / (min(s2 + h, E) - max(s2 - h, 0.0))
        if bo_f[t] > 0:
            x = min(bo_f[t] * (P - lo - a) * .5, max(s2 - max(smin, 0.0), 0.0) * eta)
            if x > 1e-6 and bo_p[t] > up / eta + wear:
                bm[t] += x
                bmgbp[t] += x * bo_p[t]
                s2 -= x / eta
        if bb_f[t] > 0:
            x = min(bb_f[t] * (P - hi + a) * .5, max(min(smax, E) - s2, 0.0) / eta)
            if x > 1e-6 and bb_p[t] < up * eta:
                bm[t] -= x
                bmgbp[t] -= x * bb_p[t]
                s2 += x * eta
        soc[t + 1] = s2
        if s2 < m_el0[m] * P / eta - 1e-6:                    # contract requirement itself, without the planning buffer
            short[t, 0] = 1
        if s2 > E - m_eh0[m] * P * eta + 1e-6:
            short[t, 1] = 1
    return net, bm, bmgbp, soc, short
