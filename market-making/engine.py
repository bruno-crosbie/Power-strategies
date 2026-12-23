"""Referee: plays a market maker against a trader and settles both at the real imbalance price.

Every delivery day (UK time) is a separate session. The clock moves in half-hours. At each step every slot between 6 h
and 30 min before delivery is quoted once, nearest first, and then, in this order: one possible customer, up to four 5 MW
trades by the trader, one possible customer. The maker sees each trade and may move its quote before the next one.

Customers arrive at random: direction is a coin toss, and the chance of trading is lambda x exp(-distance / kappa), where
distance is how far the quote is from the public forecast on the unfavourable side.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from players import Quote

RULES = json.loads((Path(__file__).resolve().parent / "rules.json").read_text())
LEADS, CLIP, HOURS = RULES["leads"], RULES["clip_mw"], RULES["slot_hours"]


def uniforms(seed: int, n: np.ndarray) -> np.ndarray:
    """Counter-based random numbers in [0, 1); same values as `u` in docs/market-making/js/mm-engine.js."""
    M = np.uint64(0xFFFFFFFF); n = np.asarray(n).astype(np.uint64)
    mul = lambda a, b: (a * b) & M
    t = (np.uint64(seed) + mul((n + np.uint64(1)) & M, np.uint64(0x6D2B79F5))) & M
    t = mul(t ^ (t >> np.uint64(15)), t | np.uint64(1))
    t = t ^ ((t + mul(t ^ (t >> np.uint64(7)), t | np.uint64(61))) & M)
    return ((t ^ (t >> np.uint64(14))) & M).astype(float) / 4294967296.0


def play_day(slot0, sip, unc, fm, ft, ref, maker, trader, seed, rules=RULES, log=None) -> dict:
    """One session. sip, unc: per slot. fm, ft, ref: maker's, trader's and public forecasts, shape (slots, 12), column = lead-1."""
    m = len(sip); cap, hmin, limit, lam, kap = (rules[k] for k in ("cap", "hmin", "limit", "lambda", "kappa"))
    U = uniforms(seed, np.arange(slot0 * LEADS * 4, (slot0 + m) * LEADS * 4)).reshape(m, LEADS, 4).tolist()
    ok = (np.isfinite(sip) & np.isfinite(unc))[:, None] & np.isfinite(fm) & np.isfinite(ft) & np.isfinite(ref)
    inv, pos = [0.0] * m, [0.0] * m; cm, ct, cc, spread = [0.0] * m, [0.0] * m, [0.0] * m, [0.0] * m
    clipped = trades = 0
    maker.new_day(m); trader.new_day(m)
    for t in range(-LEADS, m):
        a, b = max(0, t + 1), min(m - 1, t + LEADS)
        if a > b: continue
        maker.new_half_hour(a, b)
        for s in range(a, b + 1):
            L = s - t
            if not ok[s, L - 1]: continue
            f, v, p, e, u = float(fm[s, L - 1]), float(ft[s, L - 1]), float(ref[s, L - 1]), float(unc[s]), U[s][L - 1]
            q = Quote(s, L, f, p, e, 0.0)

            def quote():
                nonlocal clipped
                q.position = inv[s]; bid, ask = maker.quote(q)
                if not (math.isfinite(bid) and math.isfinite(ask)): bid = ask = p; clipped += 1
                c, h = (bid + ask) / 2, (ask - bid) / 2
                if h > cap + 1e-9 or h < hmin - 1e-9:
                    h = min(cap, max(hmin, h)); clipped += 1; bid, ask = c - h, c + h
                return bid, ask

            def fill(side, who, bid, ask):
                nonlocal trades
                px = ask if side > 0 else bid; cash = side * CLIP * px * HOURS; trades += 1
                inv[s] -= side * CLIP; cm[s] += cash; spread[s] += side * CLIP * (px - f) * HOURS
                if who: pos[s] += side * CLIP; ct[s] -= cash
                else: cc[s] -= cash
                maker.on_trade(s, side, a, b)
                if log is not None: log.append((t, s, L, side, who, px, f, v))
                return quote()

            def customer(k, bid, ask):
                side = 1 if u[k] < 0.5 else -1
                dist = ask - p if side > 0 else p - bid
                return fill(side, 0, bid, ask) if u[k + 1] < lam * math.exp(-max(0.0, dist) / kap) else (bid, ask)

            bid, ask = customer(0, *quote())
            for _ in range(4):
                side = trader.act(Quote(s, L, v, p, e, pos[s], bid, ask))
                if side not in (1, -1) or abs(pos[s] + side * CLIP) > limit: break
                bid, ask = fill(side, 1, bid, ask)
            customer(2, bid, ask)
    inv, pos, S = np.array(inv), np.array(pos), np.nan_to_num(sip)
    r = {"maker": np.array(cm) + inv * S * HOURS, "trader": np.array(ct) + pos * S * HOURS,
         "customers": np.array(cc) + (-inv - pos) * S * HOURS, "spread": np.array(spread)}
    return {**{k: float(x.sum()) for k, x in r.items()}, "slots": r, "inv": inv, "pos": pos, "clipped": clipped, "trades": trades}
