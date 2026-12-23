"""Options on the week-ahead contract: price, sensitivities, strikes, and the rows the referee needs.

A call pays max(S - K, 0) per MWh and a put max(K - S, 0), where S is the week's mean N2EX price and K the strike. They are quoted
while the week-ahead contract is quoted. Price: Bachelier, with the forecast F and the standard deviation `sd` of S - F in £/MWh.
Each player's sd is the error of its own forecast over the last 26 weeks, relative to the price level (contracts.py).

docs/terminal/js/engine.js holds the same formulas; tests/test_v2.py compares the two.
"""
from __future__ import annotations

import math

import numpy as np

STRIKES = 5
FADE = 0.923                                           # sd falls by about 8% per quoting day (2022-23, Monday to Friday)


def cdf(x: float) -> float:
    """Normal distribution function, Abramowitz and Stegun 26.2.17 (error below 1e-7). Written out so both languages agree."""
    t = 1 / (1 + 0.2316419 * abs(x)); y = math.exp(-x * x / 2) * 0.3989422804014327
    p = y * t * (0.319381530 + t * (-0.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429)))); return p if x < 0 else 1 - p


def price(F: float, K: float, sd: float, kind: int) -> tuple[float, float]:
    """(price, delta) of a call (kind +1) or put (kind -1), £/MWh."""
    if not sd > 1e-9: return max(kind * (F - K), 0.0), float(kind) if kind * (F - K) > 0 else 0.0
    d = (F - K) / sd; n = math.exp(-d * d / 2) * 0.3989422804014327; c = cdf(d); call = max((F - K) * c + sd * n, F - K, 0.0)
    return (call, c) if kind > 0 else (max(call - (F - K), 0.0), c - 1)


def greeks(F, K, sd, kind) -> dict:
    d = (F - K) / sd; n = math.exp(-d * d / 2) * 0.3989422804014327; p, delta = price(F, K, sd, kind)
    return {"price": p, "delta": delta, "gamma": n / sd, "vega": n, "theta": price(F, K, sd * FADE, kind)[0] - p}


def strike_step(unc: float) -> float:
    return next((s for s in (1, 2, 5, 10, 20, 50, 100) if s >= 0.4 * unc), 200)


def expand(B: dict) -> dict:
    """Adds ten option contracts per week-ahead contract to the arrays of book.book(). Option rows follow the other rows of the same hour."""
    n = len(B["prod"]); prod, start, end = list(B["prod"]), list(B["start"]), list(B["end"]); hours, settle = B["hours"].tolist(), B["settle"].tolist()
    kind, strike, under = [0] * n, [0.0] * n, list(range(n)); of = {}
    for c in range(n):
        if prod[c] != "W1B" or B["k0"][c] != B["k0"][c]: continue
        of[c] = []
        for kd in (1, -1):
            for j in range(STRIKES):
                K = B["k0"][c] + (j - STRIKES // 2) * B["kstep"][c]; of[c].append(len(prod)); S = settle[c]
                prod.append("OPT"); start.append(start[c]); end.append(end[c]); hours.append(hours[c]); settle.append(round(max(kd * (S - K), 0.0), 2) if S == S else math.nan); kind.append(kd); strike.append(float(K)); under.append(c)
    keys = ("clock", "c", "open", "final", "left", "maker", "trader", "public", "unc", "sdm", "sdt", "sdp"); col = {k: B[k].tolist() for k in keys}; out = {k: [] for k in keys}; fwd = {k: [] for k in ("fm", "ft")}
    N = len(col["clock"]); i = 0
    while i < N:
        j = i
        while j < N and col["clock"][j] == col["clock"][i]: j += 1
        for k in range(i, j):
            for q in keys: out[q].append(col[q][k])
            fwd["fm"].append(math.nan); fwd["ft"].append(math.nan)
        for k in range(i, j):
            c = col["c"][k]
            if c not in of or not col["sdm"][k] == col["sdm"][k]: continue
            for o in of[c]:
                row = {q: col[q][k] for q in keys}; row["c"] = o
                for who, s in (("maker", "sdm"), ("trader", "sdt"), ("public", "sdp")): row[who] = price(col[who][k], strike[o], col[s][k], kind[o])[0]
                for q in keys: out[q].append(row[q])
                fwd["fm"].append(col["maker"][k]); fwd["ft"].append(col["trader"][k])
        i = j
    return {**B, "prod": prod, "start": start, "end": end, "hours": np.array(hours, float), "settle": np.array(settle, float), "kind": np.array(kind), "strike": np.array(strike, float), "under": np.array(under),
            **{k: np.array(v) for k, v in out.items()}, **{k: np.array(v, float) for k, v in fwd.items()}}
