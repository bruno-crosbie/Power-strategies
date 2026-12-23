"""Referee of the multi-product contest: sizes, position limits, a trader with a fixed pot, customers and settlement.

Clock: every hour from 07:00 to 17:00 UK. At each step contracts whose last price has just been published are settled, then
every open contract is quoted in turn: one possible customer, up to four orders by the trader, one possible customer.

Quotes    up to three prices a side, each with a size in MW. A bigger order takes the best price first, then the next.
Limits    the referee cuts sizes that could take the market maker beyond its limit in a contract.
Pot       trader's equity = pot + settled profit + open positions at the public forecast. Each open MWh ties up a deposit of
          `deposit` x recent forecast error. An order that enlarges a position needs equity >= deposits afterwards.
          With equity at zero the trader may only reduce positions.
          A bought option ties up its value instead, because it cannot lose more than that.
Options   calls and puts on the week ahead (options.py). They trade like any other contract and settle at their payout.
Display   products marked "display" are quoted but not traded.
Customers suppliers (mostly buy) and generators (mostly sell), one lot each, fewer when the quote is far from the public
          forecast. In options most customers buy. Prices, gaps and moves are in units of the recent forecast error `unc`, so rules suit calm and wild years.
"""
from __future__ import annotations

import json
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent; sys.path.insert(0, str(ROOT.parent))
from engine import uniforms  # noqa: E402
from options import expand  # noqa: E402

RULES = json.loads((ROOT / "rules.json").read_text())


@dataclass(slots=True)
class Quote:
    """What a player is shown. `forecast` is its own view of the contract."""
    prod: str
    contract: int
    hours: float         # delivery hours: MWh = MW x hours
    left: int            # quoting steps left for this contract, this one included
    forecast: float
    public: float
    unc: float           # recent mean error of the public forecast for this product, £/MWh
    lot: float           # MW; sizes are multiples of it
    position: float      # own position in the contract, MW
    bids: list = field(default_factory=list)    # [(price, MW), ...] best first (trader only)
    offers: list = field(default_factory=list)
    equity: float = 0.0  # trader only, £
    free: float = 0.0    # equity not tied up as deposits, £ (trader only)
    kind: int = 0        # options: +1 call, -1 put; `forecast` and `public` are then option values
    strike: float = 0.0
    week: int = -1       # options: contract number of the week they are written on
    forward: float = math.nan   # own forecast of that week
    sd: float = math.nan        # own standard deviation of the week's settlement around the forecast


class Maker:
    name = "unnamed"
    def fit(self, past): raise NotImplementedError                     # past: rows of state.parquet whose delivery price was public
    def predict(self, X): raise NotImplementedError                    # -> DataFrame, columns base and peak, £/MWh, one row per row of X
    def reset(self): ...
    def new_hour(self): ...
    def quote(self, q: Quote): raise NotImplementedError               # -> (bids, offers), each [(price, MW), ...] best first
    def on_trade(self, q: Quote, side: int, mw: float): ...            # side +1: someone bought from the maker


class Trader:
    name = "unnamed"
    def fit(self, past): raise NotImplementedError                     # as for Maker
    def predict(self, X): raise NotImplementedError
    def reset(self): ...
    def act(self, q: Quote) -> float: raise NotImplementedError        # MW: + buys, - sells, 0 passes


def play(B: dict, maker: Maker, trader: Trader, seed: int, rules=RULES, log=None) -> dict:
    """B: arrays from book.book(). Returns £ per day for each side and the trader's pot over time."""
    P, cap, hmin, nl, lam, kap, flow = rules["products"], *(rules[k] for k in ("cap", "hmin", "levels", "lambda", "kappa", "flow"))
    if "OPT" in P and "k0" in B and "kind" not in B: B = expand(B)
    prod, hours, settle = B["prod"], B["hours"].tolist(), B["settle"].tolist(); n = len(prod); nd = len(B["days"])
    inv, pos = [0.0] * n, [0.0] * n; cm, ct = [0.0] * n, [0.0] * n; mark, unc = [0.0] * n, [0.0] * n; live = {}
    out = {k: np.zeros(nd) for k in ("maker", "trader", "customers", "spread")}; pot = np.zeros(nd); used = np.zeros(nd); done = 0.0; trades = 0; low = math.inf
    maker.reset(); trader.reset(); U = uniforms(seed, np.arange(len(B["c"]) * 8)).reshape(-1, 8).tolist()
    clock, c_, isopen, final, fm, ft, pub, un, left = (B[k].tolist() for k in ("clock", "c", "open", "final", "maker", "trader", "public", "unc", "left"))
    kind = B["kind"].tolist() if "kind" in B else [0] * n; strike, under = (B[k].tolist() for k in ("strike", "under")) if "kind" in B else ([0.0] * n, list(range(n)))
    nans = [math.nan] * len(clock); wm, wt, sm, st = (B[k].tolist() if k in B else nans for k in ("fm", "ft", "sdm", "sdt"))
    i = 0; N = len(clock)
    while i < N:
        j = i
        while j < N and clock[j] == clock[i]: j += 1
        day = clock[i] // 11
        for k in range(i, j):
            c = c_[k]; mark[c], unc[c] = pub[k], un[k]
            if final[k] and settle[c] == settle[c]:
                a, b = cm[c] + inv[c] * settle[c] * hours[c], ct[c] + pos[c] * settle[c] * hours[c]
                out["maker"][day] += a; out["trader"][day] += b; out["customers"][day] -= a + b; done += b; live.pop(c, None)
                if log is not None and (inv[c] or pos[c]): log.append(dict(kind="settle", k=k, c=c, price=settle[c], maker=a, trader=b, inv=inv[c], pos=pos[c]))
                inv[c] = pos[c] = 0.0
        maker.new_hour()
        def account():
            e, m = rules["pot"] + done, 0.0
            for x in live:
                e += ct[x] + pos[x] * mark[x] * hours[x]; m += abs(pos[x]) * hours[x] * (max(mark[x], 0.01) if kind[x] and pos[x] > 0 else rules["deposit"] * unc[x])
            return e, m
        for k in range(i, j):
            c = c_[k]; f, v, p, e = fm[k], ft[k], pub[k], un[k]
            if not isopen[k] or final[k] or not (f == f and v == v and p == p and e == e): continue
            R = P.get(prod[c])
            if R is None: continue
            lot, lim, H, u = R["lot"], R["limit"], hours[c], U[k]; live[c] = True; opt = kind[c]
            mine, yours = ((opt, strike[c], under[c], a[k], b[k]) if opt else () for a, b in ((wm, sm), (wt, st)))

            def quote():
                q = Quote(prod[c], c, H, left[k], f, p, e, lot, inv[c], [], [], 0.0, 0.0, *mine); b, o = maker.quote(q)
                mid = (b[0][0] + o[0][0]) / 2; h = min(cap * e, max(hmin * e, (o[0][0] - b[0][0]) / 2)); sides = []
                for s, L in ((-1, b), (1, o)):                          # s = +1: offers
                    room = lim + s * inv[c]; px = mid + s * h; z = []   # an offer that trades lowers the maker's position
                    for x, (y, mw) in enumerate(L[:nl]):
                        px = px if x == 0 else (max(px, y) if s > 0 else min(px, y)); mw = max(mw, lot) if x == 0 else mw
                        mw = min(math.floor(mw / lot + 1e-9) * lot, room)
                        if mw > 0 and (px > 0 or not opt): z.append((px, mw)); room -= mw
                    sides.append(z)
                return sides[0], sides[1], mid

            def fill(side, mw, who, B_, O_):
                nonlocal trades, low
                L = O_ if side > 0 else B_; need = mw; cost = 0.0; got = 0.0
                for px, z in L:
                    t = min(z, need); cost += t * px; got += t; need -= t
                    if need <= 0: break
                inv[c] -= side * got; cm[c] += side * cost * H; out["spread"][day] += side * (cost - got * f) * H; trades += 1
                if who: pos[c] += side * got; ct[c] -= side * cost * H
                maker.on_trade(Quote(prod[c], c, H, left[k], f, p, e, lot, inv[c], [], [], 0.0, 0.0, *mine), side, got)
                q = quote()
                if log is not None: log.append(dict(kind="trade", k=k, c=c, who=who, side=side, mw=got, price=cost / got, bids=q[0], offers=q[1], inv=inv[c], pos=pos[c]))
                return q

            def customer(z, B_, O_, mid):
                side = (1 if u[z + 1] < flow else -1) if opt else 1 if (u[z] < 0.5) == (u[z + 1] < flow) else -1; L = O_ if side > 0 else B_      # supplier or generator, usual direction or not
                if not L: return B_, O_, mid
                dist = max(0.0, side * (L[0][0] - p)) / e
                if u[z + 2] >= lam * R.get("rate", 1.0) * math.exp(-dist / (kap * cap)): return B_, O_, mid
                return fill(side, min(lot, sum(x[1] for x in L)), 0, B_, O_)

            B_, O_, mid = quote()
            if log is not None: log.append(dict(kind="quote", k=k, c=c, bids=B_, offers=O_, fair=f, view=v, public=p, unc=e, inv=inv[c], pos=pos[c]))
            if R.get("display"): continue
            B_, O_, mid = customer(0, B_, O_, mid)
            for _ in range(rules["orders"]):
                eq, dep = account(); low = min(low, eq)
                x = trader.act(Quote(prod[c], c, H, left[k], v, p, e, lot, pos[c], B_, O_, eq, eq - dep, *yours)); side = 1 if x > 0 else -1; L = O_ if side > 0 else B_
                mw = min(math.floor(abs(x) / lot + 1e-9) * lot, sum(y[1] for y in L)) if math.isfinite(x) else 0
                per = [H * rules["deposit"] * e] * 2                                               # deposit per MW: short, long
                if opt: per[1] = H * max(p, 0.01)
                shut = max(0.0, -side * pos[c])                    # MW that only close a position
                if mw > shut:
                    room = (eq - dep + shut * per[side < 0]) / per[side > 0] if eq > 0 else 0.0; mw = min(mw, shut + max(0.0, math.floor((room - 0.0) / lot + 1e-9) * lot)) if eq > 0 else min(mw, shut)
                if mw <= 0: break
                B_, O_, mid = fill(side, mw, 1, B_, O_)
            customer(4, B_, O_, mid)
        eq, dep = account(); low = min(low, eq); pot[day] = eq; used[day] = max(used[day], dep); i = j
    return {**out, "pot": pot, "used": used, "low": low, "trades": trades}
