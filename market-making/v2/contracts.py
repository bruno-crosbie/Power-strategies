"""Tradable products built from the daily curve, and what each was worth.

A contract is a product plus a delivery period. Its forecast at any time is the mean of the daily forecasts, with days whose
auction has already taken place at their real price. Settlement: mean N2EX price of the delivery days, weighted by hours.

  DAB, DAP    day-ahead base, peak      next delivery day without a price; no quote at 10:00 (auction)
  WEB         weekend base              Monday 07:00 to Friday 09:00 before
  W1B, W1P    week ahead base, peak     Monday to Friday of the week before
  W2B         two weeks ahead, base     Monday to Friday two weeks before (display only)
  M1B         month ahead, base         weekdays of the month before (display only)

The month ahead lies mostly beyond the daily curve. Its forecast is the average of the 7-day and 28-day mean prices for every player.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from options import strike_step

ROOT = Path(__file__).resolve().parent; DATA = ROOT / "data"; TZ = "Europe/London"
NAMES = {"DAB": "Day-ahead base", "DAP": "Day-ahead peak", "WEB": "Weekend base", "W1B": "Week ahead base", "W1P": "Week ahead peak", "W2B": "Two weeks ahead base", "M1B": "Month ahead base"}
ORDER = list(NAMES); HOURS = list(range(7, 18)); D = pd.Timedelta
SHOW_ONLY = {"W2B", "M1B"}
DELAY = 26 * 7                                         # days of past errors used for the uncertainty of a product


def spec(prod, today, hour):
    """Delivery days of the product quoted now, or None when it is not quoted."""
    wd = today.dayofweek
    if prod in ("DAB", "DAP"):
        if hour == 10: return None
        day = today + D(days=1 if hour < 10 else 2); return None if prod == "DAP" and day.dayofweek > 4 else [day]
    if wd > 4: return None
    if prod == "M1B": a = today.replace(day=1) + pd.offsets.MonthBegin(1); return list(pd.date_range(a, a + pd.offsets.MonthEnd(1)))
    mon = today - D(days=wd)
    if prod == "WEB": return None if wd == 4 and hour > 9 else [mon + D(days=5), mon + D(days=6)]
    k = {"W1B": 7, "W1P": 7, "W2B": 14}[prod]; return [mon + D(days=k + i) for i in range(5 if prod == "W1P" else 7)]


def day_hours(day, kind): return 12 if kind == "peak" else round((day.tz_localize(TZ) + pd.DateOffset(days=1) - day.tz_localize(TZ)) / D(hours=1))


def levels(state: pd.DataFrame) -> pd.DataFrame:
    """Mean base price of the last 7 and 28 known days at every clock."""
    s = state[state.ahead == 1]; return pd.DataFrame({"m7": s.base_7.to_numpy(), "m28": s.base_28.to_numpy()}, index=pd.MultiIndex.from_arrays([s.today, s.hour]))


def build(v: pd.DataFrame, level: pd.DataFrame, players=("public", "maker", "trader")) -> pd.DataFrame:
    """One row per contract and clock from its first quote until settlement. `open`: quoted now."""
    v = v.sort_values(["today", "hour", "ahead"]); idx = pd.MultiIndex.from_arrays([v.today, v.hour, v.day]); true = {c: v.drop_duplicates("day").set_index("day")[f"{c}_true"] for c in ("base", "peak")}
    F = {(n, c): dict(zip(idx, v[f"{n}_{c}"])) for n in players for c in ("base", "peak")}; today = sorted(v.today.unique()); have = set(today); rows = []; seen = {}; far = dict(zip(level.index, ((level.m7 + level.m28) / 2).round(2)))
    for prod in ORDER:
        kind = "peak" if prod[-1] == "P" else "base"
        for t in today:
            for h in HOURS:
                days = spec(prod, t, h)
                if days: seen.setdefault((prod, days[0]), [days, kind, []])[2].append((t, h))
    for (prod, d0), (days, kind, q) in seen.items():
        w = np.array([day_hours(x, kind) for x in days], float); hrs = w.sum(); px = true[kind].reindex(days).to_numpy(); full = np.isfinite(px).all(); opened = set(q)
        last = (days[-1] - D(days=1), 11)                                         # price of the last day is known then
        t, h = q[0]
        while (t, h) <= last and t in have:
            if prod in SHOW_ONLY and (t, h) not in opened and (t, h) != last:              # nothing is traded, so no marks are needed
                h += 1
                if h > 17: t, h = t + D(days=1), 7
                continue
            if prod == "M1B": rows.append([prod, d0, days[-1], hrs, t, h, (t, h) in opened, (t, h) == last, *[far.get((t, h), np.nan)] * len(players), float(np.dot(px, w) / hrs) if full else np.nan, 0.0]); h += 1; t, h = (t + D(days=1), 7) if h > 17 else (t, h); continue
            known = [x < t + D(days=1) or (x == t + D(days=1) and h >= 11) for x in days]; r = [prod, d0, days[-1], hrs, t, h, (t, h) in opened, (t, h) == last]
            for n in players: r.append(float(np.dot([px[i] if k else F[n, kind].get((t, h, x), np.nan) for i, (x, k) in enumerate(zip(days, known))], w) / hrs))
            rows.append(r + [float(np.dot(px, w) / hrs) if full else np.nan, 1 - float(np.dot(known, w)) / hrs]); h += 1
            if h > 17: t, h = t + D(days=1), 7
    c = pd.DataFrame(rows, columns=["prod", "start", "end", "hours", "today", "hour", "open", "final", *players, "settle", "rest"])
    return volatility(uncertainty(c), level, players).sort_values(["today", "hour", "prod"], key=lambda s: s.map(ORDER.index) if s.name == "prod" else s).reset_index(drop=True)


def uncertainty(c: pd.DataFrame) -> pd.DataFrame:
    """unc: mean error of the public forecast for this product at the same stage, over contracts settled in the last 26 weeks."""
    c = c.copy(); c["stage"] = np.where(c["prod"].isin(["DAB", "DAP"]), (c.hour <= 9).astype(int), np.where(c["prod"] == "M1B", np.minimum((c.start - c.today).dt.days // 8, 3), c.today.dt.dayofweek)); c["unc"] = np.nan
    o = c[c.open & c.settle.notna()].assign(e=lambda x: (x.settle - x.public).abs())
    e = o.groupby(["prod", "stage", "start", "end"], as_index=False).e.mean()
    for (p, s), g in c[c.open].groupby(["prod", "stage"]):
        q = e[(e["prod"] == p) & (e.stage == s)].sort_values("end"); known = (q.end + D(days=1)).to_numpy(); err = q.e.to_numpy(); t = g.today.to_numpy()
        lo = np.searchsorted(known, t - np.timedelta64(DELAY * (2 if p == "M1B" else 1), "D")); hi = np.searchsorted(known, t, side="right"); cs = np.r_[0, np.cumsum(err)]; n = hi - lo
        c.loc[g.index, "unc"] = np.where(n >= 4, (cs[hi] - cs[lo]) / np.maximum(n, 1), np.nan)
    c["unc"] = c.groupby(["prod", "start"]).unc.ffill().round(2); return c.drop(columns="stage")


def volatility(c: pd.DataFrame, level: pd.DataFrame, players) -> pd.DataFrame:
    """sd_*: standard deviation of settlement minus each player's week-ahead forecast. k0, kstep: middle strike and strike distance.

    Root mean square of the player's errors on the same weekday over the last 26 weeks, each divided by the 7-day mean price of its
    time, times today's 7-day mean. A full year, or errors in plain £, fitted 2022-23 worse. After the last quote sd falls with the
    share of the week still unpriced. Strikes are set from the public forecast at the first quote and stay fixed."""
    c = c.copy(); w = c["prod"] == "W1B"; g = c[w].copy(); lev = level.m7.clip(lower=40).reindex(pd.MultiIndex.from_arrays([g.today, g.hour])).to_numpy(); g["wd"] = g.today.dt.dayofweek
    for n in players:
        o = g[g.open & g.settle.notna()].assign(e=lambda x: ((x.settle - x[n]) / pd.Series(lev, index=g.index).reindex(x.index)) ** 2).groupby(["wd", "start", "end"], as_index=False).e.mean(); sd = pd.Series(np.nan, index=g.index)
        for d, x in g[g.open].groupby("wd"):
            q = o[o.wd == d].sort_values("end"); known = (q.end + D(days=1)).to_numpy(); t = x.today.to_numpy(); cs = np.r_[0, np.cumsum(q.e.to_numpy())]
            lo, hi = np.searchsorted(known, t - np.timedelta64(DELAY, "D")), np.searchsorted(known, t, side="right"); sd[x.index] = np.where(hi - lo >= 4, np.sqrt((cs[hi] - cs[lo]) / np.maximum(hi - lo, 1)), np.nan)
        sd = sd * lev; c[f"sd_{n}"] = (sd.groupby(g.start).ffill() * np.where(g.open, 1.0, g.rest)).round(2)
    first = c[w & c.open & c.unc.notna() & c.public.notna()].drop_duplicates("start"); step = first.unc.map(strike_step); k0 = (first.public / step).round() * step
    c["kstep"], c["k0"] = (c.start.where(w).map(dict(zip(first.start, x))) for x in (step, k0)); return c


if __name__ == "__main__":
    c = build(pd.read_parquet(DATA / "views.parquet"), levels(pd.read_parquet(DATA / "state.parquet", columns=["today", "hour", "ahead", "base_7", "base_28"]))); c.to_parquet(DATA / "contracts.parquet"); print(c.shape)
    o = c[c.open & c.settle.notna() & (c.today >= "2022-01-01")]
    until = sys.argv[1] if len(sys.argv) > 1 else "2024-01-01"; o = o[o.today < until]
    for n in ("public", "maker", "trader"): print(n); print((o.settle - o[n]).abs().groupby([o["prod"], o.start.dt.year]).mean().unstack().reindex(ORDER).round(2).to_string())
    print("unc"); print(o.groupby([o["prod"], o.start.dt.year]).unc.mean().unstack().reindex(ORDER).round(1).to_string(), o.unc.isna().sum())
