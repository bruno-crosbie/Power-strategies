"""Chance of tight supply for each winter day, 1 to 14 days ahead, made at noon UTC with what was public then. Method and marks: RULES.md

  python forecast.py build            weather of every issue on the delivery-day grid (data/ensgrid)
  python forecast.py run              all winters, each with models fitted on other winters (never a later one from 2022/23 on)
  python forecast.py score            the test, results/score.json
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

import weather as W
from model import *
from truth import BATTERY, CABLES, UNITS, STATION, STATIONS

SIMS = 4                                    # simulations per ensemble member
RES = ROOT / "results"
LEAD_H = np.r_[np.arange(0, 145, 3), np.arange(150, 361, 6)]
WINTERS = [2021, 2022, 2023, 2024, 2025, 2026]
PANEL_KIND = pd.read_csv(UNITS).set_index("u").kind.to_dict()


def winter_of(d):
    d = pd.DatetimeIndex(d)
    return np.where(d.month >= 9, d.year, d.year - 1)


def all_days():
    d = pd.date_range("2021-10-01", pd.Timestamp.now("UTC").tz_localize(None).normalize() + 14 * D)
    return d[(d.month >= 10) | (d.month <= 3)]


def grid_one(L, days):
    """Weather at the modelled local hours of each day from the run issued L days before. L = 0 is the best estimate of what happened (ensemble mean)."""
    out = {g: np.full((len(days), 51, len(HOURS), W.N[g]), np.nan, "f2") for g in W.GROUPS}
    out["tmean"] = np.full((len(days), 51, W.N["temp"]), np.nan, "f2")
    off = bst(days)
    for a, d in enumerate(days):
        f = RAW / "ens" / f"{d - L * D:%F}.npz"
        if not f.exists():
            continue
        z = np.load(f)
        h = HOURS - off[a] + 24 * L
        i = np.clip(np.searchsorted(LEAD_H, h, side="right") - 1, 0, len(LEAD_H) - 2)
        w = ((h - LEAD_H[i]) / (LEAD_H[i + 1] - LEAD_H[i]))[None, :, None].astype("f4")
        for g in W.GROUPS:
            x = z[g].astype("f4")
            if g == "solar":                                                          # mean over the step that ends at the lead
                x = np.where(np.isfinite(x), x, 0)
                out[g][a] = x[:, np.clip(np.searchsorted(LEAD_H, h, side="right"), 1, len(LEAD_H) - 1)]
            else:
                out[g][a] = x[:, i] * (1 - w) + x[:, i + 1] * w
        if L >= 1:
            s = (LEAD_H >= 24 * L - 18) & (LEAD_H <= 24 * L + 6)
            out["tmean"][a] = z["temp"][:, s].astype("f4").mean(1)
        elif (p := RAW / "ens" / f"{d - D:%F}.npz").exists():
            out["tmean"][a] = np.load(p)["temp"][:, (LEAD_H >= 6) & (LEAD_H <= 30)].astype("f4").mean(1)
    if L == 0:
        out = {k: np.nanmean(v.astype("f4"), 1) if np.isfinite(v).any() else v[:, 0] for k, v in out.items()}
    p = OUT / "ensgrid"
    p.mkdir(exist_ok=True)
    np.savez(p / f"{L}.npz", days=days.values.astype("datetime64[D]"), **out)
    return L


def grid(L, days=None):
    z = np.load(OUT / "ensgrid" / f"{L}.npz")
    d = pd.DatetimeIndex(z["days"])
    w = {k: z[k].astype("f4") for k in z.files if k != "days"}
    if days is not None:
        i = d.get_indexer(days)
        w = {k: np.where((i >= 0).reshape((-1,) + (1,) * (v.ndim - 1)), v[i], np.nan) for k, v in w.items()}
    return w


# ---------------------------------------------------------------- outturn on the same grid
def outturn(days):
    h = pd.read_parquet(OUT / "truth.parquet")
    h["off"] = np.maximum(h.locked.fillna(0), h.curtailed)
    h["windpot"] = h.wind + h.curtailed
    lt = h.index.tz_convert(UK)
    h["h"] = lt.hour
    x = h[h.h.isin(HOURS)]
    lowest = x.groupby("day").spare.agg(["min", "count"])
    # hourly value = the tighter half-hour for the margin, the mean for the parts
    cols = ["stations", "ps", "hydro", "windpot", "off", "battery", "imports", "demand", "spare", "locked", "curtailed", "drm"]
    x = x.where(~x.bad)
    g = x.assign(day=h.day, h=h.h).groupby(["day", "h"])[cols].mean()
    o = {c: g[c].unstack().reindex(index=days, columns=HOURS).values.astype("f4") for c in cols}
    y = lowest["min"].where(lowest["count"] >= 26).reindex(days).values
    return o, y


def capacity(days, o):
    """Largest wind output seen in the year before: known at the time."""
    m = pd.Series(np.nanmax(np.where(np.isfinite(o["windpot"]), o["windpot"], -1), 1), days).where(lambda v: v > 0)
    full = m.reindex(pd.date_range(days[0], days[-1]))
    return full.rolling(365, min_periods=1).max().shift(1).bfill().reindex(days).clip(lower=16500).ffill().values


def stations_table(days):
    """Announced availability of each large unit by issue day and lead, with its state and what it delivered."""
    a = pd.read_parquet(RAW / "units.parquet")
    f = pd.read_parquet(OUT / "unit_peak.parquet")
    k = pd.Series(PANEL_KIND)
    a["kind"] = a.unit.map(k)
    cables = a[a.fuel.isin(CABLES)].groupby(["day", "lead"]).mw.sum().unstack()
    a = a[a.kind.isin(STATIONS + ["PS"])].copy()
    a["date"] = a.day + pd.to_timedelta(a.lead.astype(int), unit="D")
    cap = f.groupby("u").mel.quantile(.98)
    a["cap"] = a.unit.map(cap)
    a = a[a.cap > 15]
    mel = f.set_index(["d", "u"])
    a["mel"] = mel.mel.reindex(pd.MultiIndex.from_arrays([a.date, a.unit])).values
    # the state at the time of issue; the first lead uses yesterday's list, so its state is read one day later
    a1 = a[a.lead == 2].copy()
    a1["day"], a1["lead"] = a1.day + D, np.int8(1)
    a = pd.concat([a1, a], ignore_index=True)
    a["morning"] = mel.morning.reindex(pd.MultiIndex.from_arrays([a.day, a.unit])).values
    a["up"] = (a.morning > .4 * a.cap)
    c = cables.copy()
    c.insert(0, 1, cables[2].shift(1, freq="D").reindex(cables.index))
    return a.rename(columns={"mw": "av"}).drop(columns=["fuel", "morning"]), c.ffill()


def operator_views(days, o):
    """The operator's forecasts known at issue: day peak demand less its usual error at the same lead, and hourly wind for the next two days."""
    n = pd.read_parquet(RAW / "ndfd.parquet")
    n["lead"] = (n.date - n.day).dt.days - 1                                            # published in the afternoon, so yesterday's is used
    top = np.nanmax(np.where(np.isfinite(o["demand"]), o["demand"], -1), 1)
    top = np.where(top > 0, top, np.nan)
    dem = {}
    for L in LEADS:
        g = n[n.lead == L].drop_duplicates("date").set_index("date").mw.reindex(days).values
        e = pd.Series(top - g, days)
        full = e.reindex(pd.date_range(days[0], days[-1]))
        dem[L] = g + full.rolling(21, min_periods=5).mean().shift(L + 1).reindex(days).fillna(STATION + 400.).values
    f = pd.read_parquet(RAW / "windfor.parquet")
    lt = f.t.dt.tz_convert(UK).dt.tz_localize(None)
    f["date"], f["h"] = lt.dt.normalize(), lt.dt.hour
    f["lead"] = (f.date - f.day).dt.days
    wind = {L: f[f.lead == L].pivot_table(index="date", columns="h", values="mw").reindex(index=days, columns=HOURS).values for L in (1, 2)}
    return {"demand": dem, "wind": wind}


BLEND = {"demand": .5, "wind": .4}                                                  # share of the operator's view, chosen on winters 2021/22 and 2022/23


def fit(days, o, w0, cap, share, week, train, table):
    """All parts on the training days."""
    m = {}
    sub = {k: v[train] for k, v in w0.items()}
    m["wind"] = Wind().fit(sub, o["windpot"][train], cap[train])
    m["demand"] = Demand().fit(sub, days[train], o["demand"][train])
    X = Imports().x(w0, days, o["demand"], o["windpot"], week["share"], share["cap"])
    m["imports"] = Imports().fit(X[train], share["y"][train])
    m["imports"].res = share["y"][train] - m["imports"].predict(X[train])
    m["units"] = Units().fit(table[table.date.isin(days[train]) & table.mel.notna()])
    for k in ("wind", "demand", "imports"):
        r = m[k].res
        m[k].ok = np.isfinite(r).all(1)
    m["wind"].level = np.nanmean(m["wind"].predict(sub, cap[train]) / cap[train][:, None], 1)
    m["hol"] = holiday(days[train])
    return m


def simulate(L, days, sel, m, o, w0, cap, share, table, rng, sims=SIMS, keep=False, view=None):
    """Margin of each selected day: array days x simulations x hours."""
    w = grid(L, days[sel])
    n = 51 * sims
    pos = days.get_indexer(days[sel] - L * D)                                          # issue day
    ok = np.isfinite(w["temp"]).all((1, 2, 3)) & (pos >= 21)
    out = np.full((len(sel), n, len(HOURS)), np.nan, "f4")
    parts = {}
    mem = np.tile(np.arange(51), sims)
    wind0, dem0 = m["wind"].predict(w0, cap), m["demand"].predict(w0, days)
    hol = holiday(days)
    scot0 = power(w0["wind"][..., SCOT]).mean(-1) * cap[:, None]
    windp = m["wind"].predict(w, cap[sel])
    demp = m["demand"].predict(w, days[sel])
    scot = power(w["wind"][..., SCOT]).mean(-1) * cap[sel][:, None, None]
    lev = windp.mean(2) / cap[sel][:, None]
    tg = {d: g for d, g in table[table.lead == L].groupby("date")}
    week = np.full((len(sel), len(HOURS)), np.nan, "f4")
    hydro, batt, rest, wr, dr = week.copy(), week.copy(), np.zeros(len(sel)), np.ones(len(sel)), week.copy()
    for a, p in enumerate(pos):
        if not ok[a]:
            continue
        r7, r14, r21 = slice(p - 7, p), slice(p - 14, p), slice(p - 21, p)
        with np.errstate(all="ignore"):
            week[a], hydro[a], batt[a] = np.nanmean(share["y"][r7], 0), np.nanmean(o["hydro"][r7], 0), np.nanmean(o["battery"][r14], 0)
            q = o["windpot"][r21]
            g = np.isfinite(q)
            wr[a] = np.clip(q[g].sum() / max(wind0[r21][g].sum(), 1), .8, 1.25)
            e = np.where(hol[r14][:, None], np.nan, o["demand"][r14] - dem0[r14])
            dr[a] = .8 * np.nanmean(e, 0)
            rest[a] = np.nanmean(o["other_units"][p - 4:p])
    ok &= np.isfinite(week).all(1) & np.isfinite(dr).all(1) & np.isfinite(hydro).all(1)
    X = m["imports"].x(w, days[sel], demp + dr[:, None], windp * wr[:, None, None], week, share["cap_lead"][L][sel])
    imp = m["imports"].predict(X)
    wl, wo = m["wind"].level, np.where(m["wind"].ok)[0]
    order = wo[np.argsort(wl[wo])]
    do = np.where(m["demand"].ok & ~m["hol"])[0]
    io = np.where(m["imports"].ok)[0]
    for a in np.where(ok)[0]:
        k = np.searchsorted(wl[order], lev[a][mem]) + rng.integers(-25, 26, n)           # errors from days with a similar wind level
        wres = m["wind"].res[order[np.clip(k, 0, len(order) - 1)]]
        wd = np.clip(windp[a][mem] * wr[a] + wres, 100, None)
        de = demp[a][mem] + dr[a] + m["demand"].res[do[rng.integers(0, len(do), n)]]
        if view is not None:
            g = view["demand"][L][sel[a]]
            if np.isfinite(g):
                de += BLEND["demand"] * (g - (demp[a].mean(0) + dr[a]).max())
            g = view["wind"][L][sel[a]] if L in view["wind"] else None
            if g is not None:
                wd = np.clip(wd + np.nan_to_num(BLEND["wind"] * (g - wd.mean(0))), 100, None)
        im = np.clip(imp[a][mem] + m["imports"].res[io[rng.integers(0, len(io), n)]], -1, 1) * share["cap_lead"][L][sel[a]]
        p = pos[a]
        net = Network(scot0[max(0, p - 28):p].ravel(), o["off"][max(0, p - 28):p].ravel())
        of = np.minimum(net.draw(scot[a][mem], rng), wd + 3000)
        t = tg.get(days[sel[a]])
        if t is None or len(t) < 40:
            continue
        st = m["units"].draw(t.kind.values, L, t.up.values, t.av.values, t.cap.values, n, rng) + rest[a]
        out[a] = st[:, None] + wd + im + hydro[a] + BATTERY * batt[a] - de - of
        if keep:
            parts[a] = dict(stations=st, wind=wd, demand=de, imports=im, off=of, hydro=hydro[a], battery=BATTERY * batt[a])
    return (out, parts) if keep else out


def prepare(days=None):
    days = all_days() if days is None else days
    o, y = outturn(days)
    w0 = grid(0, days)
    cap = capacity(days, o)
    table, cables = stations_table(days)
    o["other_units"] = (o["stations"] + o["ps"]).mean(1) - table[table.lead == 2].groupby("date").mel.sum().reindex(days).values
    c = {L: np.nan_to_num(cables[L].reindex(days - L * D).ffill().bfill().values, nan=8000.).astype("f4") for L in LEADS}
    share = {"cap": c[2], "cap_lead": c, "y": o["imports"] / c[2][:, None]}
    s = pd.DataFrame(share["y"])
    week = {"share": s.rolling(7, min_periods=3).mean().shift(2).bfill().values.astype("f4")}
    return days, o, y, w0, cap, table, share, week


def one_lead(L):
    days, o, y, w0, cap, table, share, week = prepare()
    wn = winter_of(days)
    good = np.isfinite(o["windpot"]).all(1) & np.isfinite(w0["temp"]).all((1, 2)) & np.isfinite(w0["tmean"]).all(1)
    rows, rng, view = [], np.random.default_rng(L), operator_views(days, o)
    for w in WINTERS:
        train = np.where(good & ((wn < w) if w > 2021 else (wn == 2022)))[0]
        sel = np.where(wn == w)[0]
        m = fit(days, o, w0, cap, share, week, train, table)
        s = simulate(L, days, sel, m, o, w0, cap, share, table, rng, view=view)
        low = s.min(2)
        at = HOURS[np.argmin(np.where(np.isfinite(s), s, 1e9).mean(1), 1)]
        for a, i in enumerate(sel):
            if np.isfinite(low[a]).all():
                rows.append((days[i], L, y[i], at[a], *np.sort(low[a]).astype("f4")))
    x = pd.DataFrame(rows, columns=["date", "lead", "y", "at", *[f"s{k}" for k in range(51 * SIMS)]])
    x.to_parquet(OUT / f"sim_{L}.parquet")
    return L, len(x)


if __name__ == "__main__":
    a = sys.argv[1]
    if a == "build":
        d = all_days()
        with ProcessPoolExecutor(3) as ex:
            list(ex.map(grid_one, range(0, 15), [d] * 15))
    if a == "run":
        with ProcessPoolExecutor(3) as ex:
            for r in ex.map(one_lead, [int(x) for x in sys.argv[2:]] or LEADS):
                print(*r, flush=True)
    if a == "score":
        import score
        score.main()
