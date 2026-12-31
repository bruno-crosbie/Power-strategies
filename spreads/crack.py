"""Crack spread rules A to F. Usage: python crack.py train | test
FUTURES_DIR = pysystemtrade data/futures folder, EIA_DIR = folder with the EIA .xls files.
"""
import json
import os
import sys

import numpy as np
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

from common import score, tstat

FUT, EIA = os.environ["FUTURES_DIR"], os.environ["EIA_DIR"]
TRAIN, TEST = ("1996-01-01", "2012-12-31"), ("2013-01-01", "2024-04-05")
# half spread + commission, $/bbl (full-size contracts, price source's cost table)
COST = {"CL": 0.012 + 2.37 / 1000, "RB": 0.00027 * 42 + 2.37 / 1000, "HO": 0.00034 * 42 + 2.37 / 1000}
W321 = {"RB": 2 / 3, "HO": 1 / 3, "CL": -1.0}
WGAS, WDIS, WRBHO = {"RB": 1.0, "CL": -1.0}, {"HO": 1.0, "CL": -1.0}, {"RB": 1.0, "HO": -1.0}


def eia(name):
    d = pd.read_excel(f"{EIA}/{name}.xls", sheet_name=1, skiprows=2).iloc[:, :2].dropna()
    return pd.Series(d.iloc[:, 1].values.astype(float), pd.to_datetime(d.iloc[:, 0]).values)


def crude_expiry(index):
    """Third business day before the 25th, or before the last business day ahead of it."""
    hol = USFederalHolidayCalendar().holidays(index[0], index[-1] + pd.Timedelta(days=60))
    bday = pd.offsets.CustomBusinessDay(holidays=hol)
    return {p: bday.rollback(pd.Timestamp(p.year, p.month, 25)) - 3 * bday for p in index.to_period("M").unique()}


def by_delivery(leg):
    """(date, delivery month as year*12+month) -> price in $/bbl, from EIA contracts 1 to 4 (settlement prices)."""
    names = {"CL": "RCLC{}d", "RB": "EER_EPMRR_PE{}", "HO": "EER_EPD2F_PE{}"}
    mult = 1 if leg == "CL" else 42
    c = {n: eia(names[leg].format(n)) for n in (1, 2, 3, 4)}
    days = sorted(set().union(*[s.index for s in c.values()]))
    days = pd.DatetimeIndex(days)
    front = pd.Series(days.year * 12 + days.month + 1, days)  # products: contract 1 lasts to the month end
    if leg == "CL":
        ex = crude_expiry(days)
        front += [int(d > ex[d.to_period("M")]) for d in days]
    t = {}
    if leg != "CL":  # gap filler: EIA has no petrol before October 2005 and patchy diesel before 2008
        name, stop = {"RB": ("GASOILINE", "2005-09-30"), "HO": ("HEATOIL", "2007-12-31")}[leg]
        m = pd.read_csv(f"{FUT}/multiple_prices_csv/{name}.csv", index_col=0, parse_dates=True)
        m = m.groupby(m.index.normalize()).last()[:stop]
        for p in ("CARRY", "FORWARD", "PRICE"):
            k = m[[p, p + "_CONTRACT"]].dropna()
            for d, v, q in zip(k.index, k[p], k[p + "_CONTRACT"].astype(int)):
                t[d, q // 10000 * 12 + q // 100 % 100] = v * mult
    for n, s in c.items():
        for d, v in s.items():
            t[d, front[d] + n - 1] = v * mult
    return t


def load():
    """Held contract: delivery two calendar months ahead, rolled at the first close of each month."""
    T = {k: by_delivery(k) for k in COST}
    days = pd.DatetimeIndex(sorted({d for d, _ in T["CL"]}))
    days = days[(days >= "1990-01-01") & (days <= TEST[1])]
    hold = pd.Series(days.year * 12 + days.month + 2, days)
    have = [all((d, hold[d]) in T[k] for k in COST) for d in days]
    days = days[np.array(have)]
    hold = hold[days]
    px = pd.DataFrame({k: [T[k][d, m] for d, m in hold.items()] for k in COST}, days)
    slope = pd.DataFrame({k: [T[k][d, m] - T[k].get((d, m + 1), np.nan) for d, m in hold.items()] for k in COST}, days)
    # overnight change of the contract held at the previous close
    ch = pd.DataFrame({k: [np.nan] + [T[k].get((b, m), np.nan) - T[k][a, m] for a, b, m in
                                      zip(days[:-1], days[1:], hold.values[:-1])] for k in COST}, days)
    roll = pd.DataFrame({k: (hold != hold.shift()).astype(float) for k in COST})
    print(f"days kept {len(days)} of {len(have)}; missing own-contract changes {int(ch.isna().any(axis=1).sum())}")
    print("share of days with a curve", slope.notna().mean().round(3).to_dict())
    return px, ch.fillna(0), roll, slope.ffill(limit=10)


def weekly(name):
    d = pd.read_excel(f"{EIA}/{name}.xls", sheet_name=1, skiprows=2).iloc[:, :2].dropna()
    s = pd.Series(d.iloc[:, 1].values.astype(float), index=pd.to_datetime(d.iloc[:, 0]))
    return s[s.index >= "1990-11-01"]


def seasonal(s, window, years=5, pct=False):
    """Deviation from the mean of the same calendar window in the previous `years` years."""
    out = np.full(len(s), np.nan)
    t, v = s.index.values, s.values
    for i in range(len(s)):
        ref = []
        for k in range(1, years + 1):
            c = (s.index[i] - pd.DateOffset(years=k)).to_datetime64()
            a, b = np.searchsorted(t, [c - np.timedelta64(window, "D"), c + np.timedelta64(window, "D")])
            if b <= a:
                break
            ref.append(np.nanmean(v[a:b]))
        else:
            out[i] = v[i] / np.mean(ref) - 1 if pct else v[i] - np.mean(ref)
    return pd.Series(out, s.index)


def unit(s, n):
    """Scale to -1..1: value over twice its trailing standard deviation about zero."""
    return (s / (2 * np.sqrt((s ** 2).rolling(n, min_periods=n // 3).mean()))).clip(-1, 1)


def to_daily(w, idx):
    """Week ending Friday t is usable for a trade on Friday t+7: it enters the Thursday signal row of t+6."""
    w = w.copy()
    w.index = w.index + pd.Timedelta(days=6)
    return w.reindex(idx.union(w.index)).ffill().reindex(idx)


def crack(px, w):
    return sum(px[k] * v for k, v in w.items())


def rules(px, ch, slope):
    """rule -> version -> list of (leg weights, signal in -1..1 known at that day's close)"""
    c321, gap = crack(px, W321), px.RB - px.HO
    z = lambda s, n: ((s - s.rolling(n).mean()) / s.rolling(n).std() / 2).clip(-1, 1)
    R = {k: {} for k in "ABCDEF"}
    R["I"] = {"always long": [(W321, c321 * 0 + 1)]}
    season = unit(seasonal(c321, 15), 750)
    for nm, s in (("250d", z(c321, 250)), ("500d", z(c321, 500)), ("season", season)):
        R["A"][f"{nm} both"] = [(W321, -s)]
        R["A"][f"{nm} buy only"] = [(W321, (-s).clip(lower=0))]
    gas, dis = weekly("WGTSTUS1w"), weekly("WDISTUS1w")
    tot = (gas + dis).dropna()
    dev = {k: seasonal(s, 10, pct=True) for k, s in (("gas", gas), ("dis", dis), ("tot", tot))}
    sig = lambda s: to_daily(unit(s, 156), px.index)
    for nm, f in (("level", lambda s: s), ("4wk change", lambda s: s.diff(4))):
        R["B"][f"{nm} 3-2-1"] = [(W321, -sig(f(dev["tot"])))]
        R["B"][f"{nm} by product"] = [({k: v / 2 for k, v in WGAS.items()}, -sig(f(dev["gas"]))),
                                      ({k: v / 2 for k, v in WDIS.items()}, -sig(f(dev["dis"])))]
    cs, gs = crack(slope, W321), slope.RB - slope.HO
    for n in (20, 60):
        R["C"][f"raw {n}d"] = [(W321, unit(cs.rolling(n).mean(), 750))]
        R["C"][f"seasonal {n}d"] = [(W321, unit(seasonal(cs.rolling(n).mean().dropna(), 15), 750))]
    rel = -sig(dev["gas"] - dev["dis"])
    curve = unit(seasonal(gs.rolling(20).mean().dropna(), 15), 750)
    R["D"] = {"stocks": [(WRBHO, rel)], "curve": [(WRBHO, curve)], "both": [(WRBHO, (rel + curve) / 2)],
              "gap reversal": [(WRBHO, -unit(seasonal(gap, 15), 750))]}
    a = crack(ch, W321).cumsum()
    sd = a.diff().rolling(60).std()
    tr = {n: (a.diff(n) / (sd * np.sqrt(n)) / 2).clip(-1, 1) for n in (60, 120, 250)}
    R["E"] = {f"{n}d": [(W321, s)] for n, s in tr.items()}
    R["E"]["average"] = [(W321, sum(tr.values()) / 3)]
    runs = seasonal(weekly("WPULEUS3w"), 10)
    for n in (1, 4, 13):
        R["F"][f"{n}wk"] = [(W321, -sig(runs.rolling(n).mean()))]
    return R


def pnl(parts, ch, roll, span):
    """Weekly Friday trades on Thursday's signal; returns daily gross and cost, fraction of capital."""
    idx = ch.index
    trade = pd.Series(idx.to_period("W-FRI"), idx)
    last = (trade != trade.shift(-1)).values  # last session of the week (Friday, or before a holiday)
    pos = pd.DataFrame(0.0, idx, list(COST))
    for w, s in parts:
        vol = crack(ch, w).rolling(60).std() * np.sqrt(252)
        tgt = (s * 0.10 / vol).shift(1).where(last)  # previous session's signal, dealt at this close
        tgt = tgt.ffill().fillna(0)
        for k, v in w.items():
            pos[k] += tgt * v
    held = pos.shift(1).fillna(0)
    gross = (held * ch).sum(axis=1)
    c = pd.Series(COST)
    cost = (((pos - held).abs() + 2 * held.abs() * roll) * c).sum(axis=1)
    return gross[span[0]:span[1]], cost[span[0]:span[1]]


def main(mode):
    px, ch, roll, slope = load()
    R = rules(px, ch, slope)
    path = "results/frozen.json"
    book = json.load(open(path)) if os.path.exists(path) else {}
    if mode == "train":
        for r, vs in R.items():
            t = {}
            for v, parts in vs.items():
                g, c = pnl(parts, ch, roll, TRAIN)
                t[v] = round(tstat(g - c), 3)
            best = max(t, key=t.get)
            book[r] = dict(version=best, train_t=t[best], all_versions=t)
            print(r, best, t)
        json.dump(book, open(path, "w"), indent=1)
        return
    out, days = {}, {}
    for r, vs in R.items():
        g, c = pnl(vs[book[r]["version"]], ch, roll, TEST)
        out[r] = score(g, c, book[r]["train_t"]) | dict(version=book[r]["version"], train_t=book[r]["train_t"])
        days[r] = g - c
        print(r, {k: v for k, v in out[r].items() if k != "by_year"})
    json.dump(out, open("results/crack_unseen.json", "w"), indent=1)
    pd.DataFrame(days).round(6).to_csv("results/crack_unseen_daily.csv")


if __name__ == "__main__":
    main(sys.argv[1])
