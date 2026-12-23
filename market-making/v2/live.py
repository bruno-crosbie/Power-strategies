"""Quotes of the current day for the terminal. Started about every half-hour by .github/workflows/terminal.yml.

Every hour from 07:00 to 17:00 UK is computed once, from data published by then, and never changed. A run also fills hours missed
since the last one; timing rules are those of the backtest (state.py), so a late run gives the same numbers. Hours from 11:00
wait until NESO has published the next day's auction price. The curve is refitted on the first run of each month.

  live/history.parquet   training rows of the curve (08:00 and 13:00 only; using all hours changes forecasts by £0.1 to £0.4)
  live/views.parquet     price curves since October 2025, for the uncertainty of each product
  live/days/*.parquet    one file per live day: its curves and training rows
  docs/terminal/data/live.json, live/*.json    what the page adds to book.json; finished months are moved into book.json

  python v2/live.py                 normal run
  python v2/live.py init [DAY]      start from data/state.parquet and data/match_views.parquet; first live day after DAY
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

import gas
import state as st
from contracts import DATA, build
from contest import MAKER, TRADER, load, match, predict
from curve import PLAYERS, Curve
from export_terminal import WEB, outages, pack, unpack

ROOT = Path(__file__).resolve().parent; LIVE = ROOT / "live"; HIST, VIEWS, DAYS = LIVE / "history.parquet", LIVE / "views.parquet", LIVE / "days"
INDEX, OUT = WEB / "live.json", WEB / "live"; TZ, D = st.TZ, pd.Timedelta
COLS = ("maker", "trader", "public", "unc", "sd_maker", "sd_trader", "sd_public"); FROM, SEASON = "2026-12-22", "2027-01-01"; WAIT = D(minutes=10)      # publication delay allowed for


warnings.filterwarnings("ignore", "Mean of empty slice|Degrees of freedom", RuntimeWarning)      # inputs that do not exist one day ahead


def slim(d):
    d = d.copy()
    for c in d.select_dtypes("float64"): d[c] = d[c].astype("float32").round(3)
    return d


def save(d, f): d.to_parquet(f, compression="zstd", compression_level=19, index=False)


def init(until=None):
    DAYS.mkdir(parents=True, exist_ok=True); s, v = pd.read_parquet(DATA / "state.parquet"), pd.read_parquet(DATA / "match_views.parquet")
    if until: s, v = s[s.today <= until], v[v.today <= until]
    save(slim(s[s.hour.isin([8, 13]) & ~s.settled]), HIST); save(slim(v[v.today >= "2025-10-01"]), VIEWS); print("starts after", v.today.max().date())


def recent(now):
    """Published data of the last twelve days, and all auction prices."""
    S = st.v1._imb().SOURCES; a, b = now.floor("D") - D(days=12), now.ceil("h"); w = S["windfor"](a, b)
    return {"n2ex": st.pull_n2ex(), "mid": S["mid"](a, b)[["start", "mid"]].astype({"start": st.UTC}), "sp": S["system_prices"](a, b)[["start", "sip"]].astype({"start": st.UTC}),
            "wind": w.assign(value=w.value / 1000).astype({"publish": st.UTC, "target": st.UTC}), **{n: st.pull_daily(n, a.tz_localize(None), now.tz_localize(None).normalize()) for n in st.DAILY}}


def due(now, last):
    """Clocks after `last` that can be computed at `now` (UTC)."""
    t = pd.DatetimeIndex([d + D(hours=h) for d in pd.date_range(last.normalize(), now.tz_convert(TZ).tz_localize(None).normalize()) for h in st.HOURS])
    return t[(t > last) & (t.tz_localize(TZ) + WAIT <= now)]


def add(B, X):
    """Appends one day's file to the arrays of book.json. The page does the same (terminal.js, `join`)."""
    at = {(p, s): i for i, (p, s) in enumerate(zip(B["prod"], B["start"]))}; col = {k: unpack(B[k]).tolist() for k in ("clock", "c", "left", "flag", "maker", "trader", "public", "unc", "sdm", "sdt", "sdp", "settle")}
    for p, s, e, h, k0, ks in X["contracts"]:
        if (p, s) in at: continue
        at[p, s] = len(B["prod"]); B["prod"].append(p); B["start"].append(s); B["end"].append(e); B["hours"].append(h); B["k0"].append(k0); B["kstep"].append(ks); col["settle"].append(np.nan)
    for p, s, x in X["settled"]: col["settle"][at[p, s]] = x
    for r in X["rows"]:
        p, s, *z = r; z = [np.nan if x is None else x for x in z]
        for k, x in zip(("clock", "left", "flag", "maker", "trader", "public", "unc", "sdm", "sdt", "sdp"), z): col[k].append(x)
        col["c"].append(at[p, s])
    for k, x in col.items(): B[k] = pack(x, B[k]["scale"], "<" + B[k]["type"])
    B["days"] = max(B["days"], X["i"] + 1)


def publish(c, new, v, raw, now, prices):
    """Writes the page file of every day that has new rows, keeping the rows already there."""
    first = pd.Timestamp(json.loads((WEB / "book.json").read_text())["first"]); OUT.mkdir(exist_ok=True); num = lambda x: None if x != x else round(float(x), 2)
    left = c.assign(o=c.open.astype(int)).iloc[::-1].groupby(["prod", "start"]).o.cumsum().iloc[::-1]; S = st.v1._imb()
    for day, hours in new.groupby("today").hour:
        f = OUT / f"{day.date()}.json"; i = (day - first).days; X = json.loads(f.read_text()) if f.exists() else {"day": str(day.date()), "i": i, "contracts": [], "settled": [], "rows": [], "news": None, "curve": {}}
        r = c[(c.today == day) & c.hour.isin(hours)]
        for x in r.drop_duplicates(["prod", "start"]).itertuples():
            if x.unc == x.unc or x.prod != "W1B": X["contracts"] += [y for y in [[x.prod, str(x.start.date()), str(x.end.date()), int(x.hours), num(x.k0), num(x.kstep)]] if y not in X["contracts"]]
        for x, n in zip(r.itertuples(), left.loc[r.index]):
            X["rows"].append([x.prod, str(x.start.date()), i * 11 + x.hour - 7, int(n), int(x.open) + 2 * int(x.final), *(num(getattr(x, k)) for k in COLS)])
            if x.final and x.settle == x.settle: X["settled"].append([x.prod, str(x.start.date()), num(x.settle)])
        for h in {8, 13} & set(hours): z = v[(v.today == day) & (v.hour == h) & (v.ahead <= 14)].set_index("ahead").reindex(range(1, 15)); X["curve"][str(h)] = [[num(a), num(b)] for a, b in zip(z.maker_base, z.maker_peak)]
        X["prices"] = {str(d.date()): [num(a), num(b)] for d, a, b in prices[(prices.index >= day - D(days=1)) & (prices.index <= day + D(days=1))].itertuples() if a == a}
        q = [x for d in (day - D(days=1), day) for x in S.get("datasets/REMIT", {"publishDateTimeFrom": f"{d.date()}T00:00Z", "publishDateTimeTo": f"{(d + D(days=1)).date()}T00:00Z"})]
        X["news"] = outages(pd.DataFrame(q), first, day)
        f.write_text(json.dumps(X, separators=(",", ":")))


def roll(today):
    """Moves the files of finished months into book.json, curve.json and news.json, so that the page never needs more than about 31."""
    old = [f for f in sorted(OUT.glob("*.json")) if f.stem[:7] < str(today)[:7]]
    if not old: return
    B, C, N = (json.loads((WEB / f"{k}.json").read_text()) for k in ("book", "curve", "news")); first = pd.Timestamp(B["first"]); m, base, peak = (unpack(C[k]) for k in ("curve", "base", "peak"))
    for f in old:
        X = json.loads(f.read_text()); add(B, X); n = B["days"]; m = np.r_[m, np.full(max(0, n * 56 - len(m)), np.nan)]; base, peak = (np.r_[a, np.full(max(0, n + 20 - len(a)), np.nan)] for a in (base, peak))
        for h, q in X["curve"].items(): k = X["i"] * 56 + (28 if h == "13" else 0); m[k:k + 28] = [np.nan if x is None else x for y in q for x in y]
        for d, (a, b) in X["prices"].items(): k = (pd.Timestamp(d) - first).days; base[k], peak[k] = a, np.nan if b is None else b
        for k in N: N[k] += X["news"][k]
        f.unlink()
    C = {"curve": pack(m, .1, "<i2"), "base": pack(base, .01), "peak": pack(peak, .01)}
    for k, x in (("book", B), ("curve", C), ("news", N)): (WEB / f"{k}.json").write_text(json.dumps(x, separators=(",", ":")))


def season(c, last):
    """Score of the contest: all quotes since the start of the season, on contracts settled by now. Contracts still open stay
    in the book, so the customers of past hours never change."""
    if str(last)[:10] < SEASON: return
    end = str((last.normalize() + D(days=1)).date())
    s, day = match(c[c.today >= SEASON], SEASON, end, complete=False)
    (WEB / "season.json").write_text(json.dumps({"to": str(last.date()), "score": s, "maker": day.maker.round().astype(int).tolist(), "trader": day.trader.round().astype(int).tolist()}, separators=(",", ":")))


def main(now=None):
    now = now or pd.Timestamp.now(tz="UTC"); files = sorted(DAYS.glob("*.parquet")); old = pd.concat([pd.read_parquet(VIEWS), *[x[x.kind == "view"].drop(columns="kind").dropna(axis=1, how="all") for x in map(pd.read_parquet, files)]], ignore_index=True)
    last = (old.today + pd.to_timedelta(old.hour, "h")).max(); t = due(now, last)
    if not len(t): print("nothing due"); return
    raw = recent(now); P = st.daily_prices(raw["n2ex"]); ok = [x for x in t if (x.normalize() + D(days=1 if x.hour >= 11 else 0)) in P.base.dropna().index]; t = t[:len(ok)] if ok == list(t[:len(ok)]) else t[:next(i for i, x in enumerate(t) if x not in ok)]
    if not len(t): print("waiting for the auction price"); return
    s = st.build(raw, t[0].normalize(), t[-1].normalize()); s = s[(s.today + pd.to_timedelta(s.hour, "h")).isin(t)]; past = pd.concat([pd.read_parquet(HIST), *[x[x.kind == "state"].drop(columns="kind").dropna(axis=1, how="all") for x in map(pd.read_parquet, files)]], ignore_index=True)
    for c in ("base", "peak"): x = P[c].reindex(past.day).to_numpy(); past[c] = np.where(np.isfinite(x), x, past[c])      # days before Sep 2021 keep the within-day index
    parts = []
    for m0, te in s[~s.settled].groupby(s.today.dt.to_period("M").dt.to_timestamp()):
        out = te[["clock", "today", "hour", "day", "ahead"]].copy(); fit = past[past.day <= m0 - D(days=1)]
        for n, p in (("public", Curve(**PLAYERS["public"])), ("maker", load(MAKER)), ("trader", load(TRADER))): p.fit(fit.copy()); out[f"{n}_base"], out[f"{n}_peak"] = predict(p, te).T
        parts.append(out)
    v = pd.concat(parts); keep = s[s.hour.isin([8, 13]) & ~s.settled]
    for day in v.today.unique():
        f = DAYS / f"{day.date()}.parquet"; x = pd.concat([*([pd.read_parquet(f)] if f.exists() else []), slim(v[v.today == day]).assign(kind="view"), slim(keep[keep.today == day]).assign(kind="state")], ignore_index=True); save(x, f)
    allv = pd.concat([old, v], ignore_index=True); allv["day"] = allv.day.astype("datetime64[ns]"); allv["today"] = allv.today.astype("datetime64[ns]")
    for c in ("base", "peak"): allv[f"{c}_true"] = P[c].reindex(allv.day).to_numpy()
    a = allv.today.min(); lv = level_history(P, allv); c = build(allv, lv); new = pd.DataFrame({"today": t.normalize(), "hour": t.hour}); season(c, t[-1]); roll(t[-1].date()); publish(c, new, v, raw, now, P[P.index >= a])
    INDEX.write_text(json.dumps({"from": FROM, "days": sorted(f.stem for f in OUT.glob("*.json")), "last": t[-1].strftime("%Y-%m-%d %H:%M"), "run": now.tz_convert(TZ).strftime("%Y-%m-%d %H:%M")})); 
    if 8 in t.hour:                                                                  # once a day; the ONS file changes weekly
        try: gas.main()
        except Exception as x: print("gas price not updated:", x)
    print("added", len(t), "hours up to", t[-1])


def level_history(P, v):
    """7-day and 28-day mean price known at every clock of v (as in state.build)."""
    q = v[["today", "hour"]].drop_duplicates(); d = q.today + pd.to_timedelta((q.hour >= 11).astype(int), "D"); b = P.base.reindex(pd.date_range(P.index[0], max(P.index[-1], d.max())))
    return pd.DataFrame({"m7": b.rolling(7, min_periods=5).mean().reindex(d).to_numpy(), "m28": b.rolling(28, min_periods=15).mean().reindex(d).to_numpy()}, index=pd.MultiIndex.from_arrays([q.today, q.hour]))


if __name__ == "__main__": init(*sys.argv[2:3]) if sys.argv[1:2] == ["init"] else main()
