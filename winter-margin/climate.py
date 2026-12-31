"""How often a winter runs short: 76 winters of weather (1950/51 to 2025/26) against the fleet of one winter, with random breakdowns.

  python climate.py fit        fit the parts on ERA5 and the outage chains, save data/climate_fit.pkl
  python climate.py replay     fleets of the past winters: does the count of tight days fit? (mark 6)
  python climate.py now        this winter's fleet: results/winter.json and the table for the page
"""
from __future__ import annotations

import json
import pickle
import sys

import numpy as np
import pandas as pd

from forecast import PANEL_KIND, RES, WINTERS, all_days, capacity, outturn, stations_table, winter_of
from model import *
from truth import BATTERY, STATIONS

TILE = 6                                 # outage histories per weather winter


def era(days):
    z = np.load(RAW / "era5.npz")
    t = pd.DatetimeIndex(z["t"])
    pos = pd.Series(np.arange(len(t)), t)
    h = HOURS[None] - bst(days)[:, None]
    q = days.values[:, None].astype("datetime64[h]") + h.astype("timedelta64[h]")
    i = pos.reindex(pd.DatetimeIndex(q.ravel()).as_unit(t.unit)).values.reshape(q.shape)
    ok = np.isfinite(i).all(1)
    i = np.nan_to_num(i).astype(int)
    w = {g: np.where(ok[:, None, None], z[g][i], np.nan).astype("f4") for g in ("wind", "ewind", "temp", "etemp", "ftemp", "solar")}
    T = pd.DataFrame(z["temp"], t)
    m = T.rolling(24).mean()
    w["tmean"] = m.reindex(pd.DatetimeIndex(days + pd.Timedelta(hours=6)).as_unit(t.unit)).values.astype("f4")
    return w


def chains():
    """Daily state of every station unit: chance of failing and of returning by kind, and its output share when up."""
    f = pd.read_parquet(OUT / "unit_peak.parquet")
    f["kind"] = f.u.map(PANEL_KIND)
    f = f[f.kind.isin(STATIONS + ["PS"])]
    cap = f.groupby("u").mel.quantile(.98)
    f["r"] = f.mel / f.u.map(cap)
    f = f[f.u.map(cap) > 15].sort_values(["u", "d"])
    f["w"] = winter_of(f.d)
    alive = f.groupby(["w", "u"]).r.apply(lambda r: (r > .3).mean() > .03)
    f = f[pd.MultiIndex.from_arrays([f.w, f.u]).isin(alive[alive].index)]
    f["up"], f["m"] = f.r > .3, f.d.dt.month
    same = (f.u == f.u.shift(-1)) & ((f.d.shift(-1) - f.d).dt.days == 1)
    f["next"] = f.up.shift(-1).where(same)
    out = {"cap": cap, "alive": alive[alive].reset_index()[["w", "u"]]}
    cold = f.m.isin([12, 1, 2])
    for name, s in (("mild", f[~cold]), ("cold", f[cold])):
        s = s[s.next.notna()]
        g = s.groupby(["kind", "up"]).next.agg(["mean", "count"])
        out[name] = {k: (1 - float(g.loc[(k, True), "mean"]), float(g.loc[(k, False), "mean"]) if (k, False) in g.index else .1) for k in s.kind.unique()}
    out["share"] = {k: np.quantile(x.r[x.up].clip(upper=1.05), np.linspace(0, 1, 101)) for k, x in f.groupby("kind")}
    out["start"] = f.groupby(["w", "u"]).up.first()
    return out


def stations(ch, units, days, n, rng, start=None):
    """n histories of the total daily limit: days x n."""
    kind = np.array([PANEL_KIND[u] for u in units])
    cap = ch["cap"].reindex(units).values
    tot = np.zeros((len(days), n), "f4")
    p = {s: np.array([ch[s].get(k, (.03, .1)) for k in kind]) for s in ("mild", "cold")}
    st = p["mild"][:, 1] / p["mild"].sum(1)
    up = rng.random((n, len(units))) < (st if start is None else start)
    sh = np.stack([ch["share"][k] for k in kind])
    lvl = sh[np.arange(len(units)), rng.integers(0, 101, (n, len(units)))]
    for d, day in enumerate(days):
        q = p["cold" if day.month in (12, 1, 2) else "mild"]
        r = rng.random(up.shape)
        up = np.where(up, r >= q[:, 0], r < q[:, 1])
        new = rng.random(up.shape) < .15                                            # a partial limit lasts about a week
        lvl = np.where(new, sh[np.arange(len(units)), rng.integers(0, 101, up.shape)], lvl)
        tot[d] = (up * lvl * cap).sum(1)
    return tot


def season(days, need):
    s = ((pd.DatetimeIndex(days).dayofyear.values + 184) % 366 - 180) / 90.
    return np.column_stack([need, s, s ** 2, s ** 3])


def fit():
    days = all_days()
    days = days[days <= pd.Timestamp("2026-12-24")]
    o, y = outturn(days)
    w = era(days)
    cap = capacity(days, o)
    table, cables = stations_table(days)
    cc = cables[2].reindex(days - 2 * D).ffill().bfill().values.astype("f4")
    wn = winter_of(days)
    good = np.isfinite(o["windpot"]).all(1) & np.isfinite(o["demand"]).all(1) & np.isfinite(w["temp"]).all((1, 2)) & np.isfinite(w["tmean"]).all(1)
    tr = np.where(good)[0]
    sub = {k: v[tr] for k, v in w.items()}
    wind = Wind().fit(sub, o["windpot"][tr], cap[tr])
    # demand falls from year to year as embedded output and saving grow: the fit is for the level of the newest winter
    lvl = {}
    dem = Demand().fit(sub, days[tr], o["demand"][tr])
    for k in range(3):
        lvl = {v: np.nanmean(dem.res[wn[tr] == v]) + lvl.get(v, 0) for v in WINTERS}
        adj = np.array([lvl[v] for v in wn[tr]])[:, None]
        dem = Demand().fit(sub, days[tr], o["demand"][tr] - adj)
    X = Imports().x(w, days, o["demand"], o["windpot"], np.zeros((len(days), len(HOURS)), "f4"), cc)
    yi = o["imports"] / cc[:, None]
    ilv, imp = {v: 0. for v in WINTERS}, None
    for k in range(3):
        adj = np.array([ilv[v] for v in wn[tr]])[:, None]
        imp = Imports().fit(X[tr], yi[tr] - adj)
        r = yi[tr] - adj - imp.predict(X[tr])
        ilv = {v: ilv[v] + float(np.nanmean(r[wn[tr] == v])) for v in WINTERS}
    imp.res = r - np.nanmean(r)
    fitd = dict(wind=wind, demand=dem, imports=imp, demand_level=lvl, import_level=ilv, chains=chains(), days=days, cap=cap, cables=cc, good=good,
                hydro=np.array([np.nanmean(o["hydro"][wn == v], 0) for v in WINTERS]), battery={v: float(np.nanmean(o["battery"][wn == v])) for v in WINTERS},
                rest={v: float(np.nanmean((o["stations"] + o["ps"]).mean(1)[wn == v])) for v in WINTERS})
    # Owners keep stations ready when the weather makes supply tight, and plan maintenance for mild weeks: daily limits against season and expected residual demand
    need = (dem.predict(w, days) - wind.predict(w, cap))[:, 9:14].mean(1)
    st = (o["stations"] + o["ps"]).mean(1)
    A = season(days, need)
    b = np.isfinite(st) & np.isfinite(A).all(1)
    D1 = np.column_stack([A] + [wn == v for v in WINTERS]).astype(float)
    c = np.linalg.lstsq(D1[b], st[b], rcond=None)[0]
    fitd["ready"] = c[:A.shape[1]]
    print("station limits: MW per GW of expected residual demand", round(c[0] * 1000), "explained", round(1 - np.var(st[b] - D1[b] @ c) / np.var(st[b] - pd.Series(st[b]).groupby(wn[b]).transform("mean").values), 2))
    # Cables bring more when stations are missing: MW of extra imports per MW of station limits below the usual level
    an = (st - D1 @ c)[tr]
    rm = imp.res[:, 9:14].mean(1) * cc[tr]
    k = np.isfinite(an) & np.isfinite(rm)
    fitd["reply"] = float(np.polyfit(an[k], rm[k], 1)[0])
    fitd["station_mean"] = {v: float(np.nanmean(st[wn == v])) for v in WINTERS}
    fitd["station_seen"] = np.isfinite(st)
    print("imports: MW per MW of missing stations", round(-fitd["reply"], 2), "corr", round(np.corrcoef(an[k], rm[k])[0, 1], 2))
    scot = power(w["wind"][..., SCOT]).mean(-1) * cap[:, None]
    fitd["north"] = {v: (scot[wn == v].ravel(), o["off"][wn == v].ravel()) for v in WINTERS}
    fitd["y"] = pd.Series(y, days)
    fitd["r2"] = {k: 1 - float(np.nanvar(m.res) / np.nanvar(t)) for k, m, t in (("wind", wind, o["windpot"][tr]), ("demand", dem, o["demand"][tr]), ("imports", imp, yi[tr]))}
    fitd["mae"] = {"wind": float(np.nanmean(abs(wind.res))), "demand": float(np.nanmean(abs(dem.res))), "imports": float(np.nanmean(abs(imp.res)) * np.nanmean(cc))}
    pickle.dump(fitd, open(OUT / "climate_fit.pkl", "wb"))
    print("explained", fitd["r2"], "mean miss MW", fitd["mae"], "\nlevels", lvl, ilv)
    print({k: (np.round(v, 3)) for k, v in fitd["chains"]["cold"].items()})
    return fitd


def winter_days(ref, w, v):
    """The days of winter w moved to weather winter v."""
    y = ref.year - w + v
    return pd.DatetimeIndex([pd.Timestamp(a, m, 28 if m == 2 and d == 29 and not pd.Timestamp(a, 1, 1).is_leap_year else d) for a, m, d in zip(y, ref.month, ref.day)])


def simulate(f, w, rng, months=(10, 11, 12, 1, 2, 3), skip=None, unit_filter=None, parts=False, only=None, n=TILE):
    """Weather winters 1950 to 2025 on the fleet of winter w. Returns days (month, day), and margins: weather winters x days x histories x hours."""
    ref = pd.date_range(f"{w}-10-01", f"{w + 1}-03-31")
    ref = ref[ref.month.isin(months)]
    ch = f["chains"]
    un = ch["alive"].u[ch["alive"].w == w].values
    if unit_filter is not None:
        un = unit_filter(un)
    k = WINTERS.index(w)
    wn = winter_of(f["days"])
    cap = float(np.nanmedian(f["cap"][wn == w]))
    byday = pd.Series(f["cables"], f["days"])
    cab = byday.reindex(ref).ffill().bfill().values if w < 2026 else np.where(ref <= f["days"][-1], byday.reindex(ref).ffill().values, 9800.)
    # units too small for the outage tables: the mean gap between the metered total and the listed units
    net = Network(*f["north"][w])
    res = {}
    # the level is what the fleet of this winter showed under its own weather
    seen = f["days"][(wn == w) & f["station_seen"]]
    q = ref.isin(seen)
    x = era_cached(winter_days(ref, w, w) if w < 2026 else ref.where(q, ref[0]))
    need = (f["demand"].predict(x, ref) + f["demand_level"][w] - f["wind"].predict(x, np.full(len(ref), cap)))[:, 9:14].mean(1)
    middle = np.nanmean((season(ref, need) @ f["ready"])[q])
    pilot = stations(ch, un, ref, 300, rng)
    usual = pilot.mean(1)
    rest = f["station_mean"][w] - usual[q].mean()
    for v in only or [x for x in range(1950, 2026) if x != skip]:
        dd = winter_days(ref, w, v)
        x = era_cached(dd)
        P = f["wind"].predict(x, np.full(len(dd), cap))
        DM = f["demand"].predict(x, ref) + f["demand_level"][w]                    # weekdays and holidays of the winter studied
        X = f["imports"].x(x, ref, DM, P, np.zeros((len(ref), len(HOURS)), "f4"), cab)
        IM = f["imports"].predict(X) + f["import_level"][w]
        lev = P.mean(1) / cap
        wl = np.nanmean((f["wind"].predict_level), 1)
        o = np.argsort(wl)
        j = np.clip(np.searchsorted(wl[o], lev)[:, None] + rng.integers(-40, 41, (len(dd), n)), 0, len(o) - 1)
        wd = np.clip(P[:, None] + f["wind"].res[o[j]], 100, None)
        de = DM[:, None] + f["demand"].res[o[j]]                                        # the misses of one past day stay together
        im = np.clip(IM[:, None] + f["imports"].res[o[j]], -1, 1) * cab[:, None, None]
        sc = power(x["wind"][..., SCOT]).mean(-1) * cap
        of = np.minimum(net.draw(np.repeat(sc[:, None], n, 1), rng), wd + 3000)
        chain = stations(ch, un, ref, n, rng)
        im = np.clip(im + (f["reply"] * (chain - usual[:, None]))[..., None], -cab[:, None, None], cab[:, None, None])
        A = season(ref, (DM - P)[:, 9:14].mean(1)) @ f["ready"]
        st = chain + rest + (A - middle)[:, None]
        base = st[..., None] + wd + im + f["hydro"][k] - de - of
        res[v] = dict(base=base.astype("f4"), wind=wd, demand=de, imports=im, off=of, stations=st) if parts else base.astype("f4")
    return ref, res


_store = {}


def era_cached(dd):
    if "days" not in _store:
        a = pd.date_range("1950-10-01", "2026-04-01")
        a = a[(a.month >= 10) | (a.month <= 4)]
        _store["w"], _store["days"] = era(a), a
    i = _store["days"].get_indexer(dd)
    return {k: v[i] for k, v in _store["w"].items()}


def shortage(base, battery, hours):
    """Hours and MWh short after exports are stopped elsewhere, with batteries of limited energy: base is ... x hours without batteries."""
    d = np.clip(-base, 0, None)
    e = battery * hours
    used = np.minimum(d, battery)
    left = np.clip(e - np.cumsum(used, -1) + used, 0, None)
    return d - np.minimum(used, left)


def load():
    f = pickle.load(open(OUT / "climate_fit.pkl", "rb"))
    d = f["days"]
    tr = np.where(f["good"])[0]
    f["wind"].predict_level = f["wind"].predict(era_cached(d[tr]), f["cap"][tr]) / f["cap"][tr][:, None]
    ok = np.isfinite(f["imports"].res).all(1)
    ok &= np.isfinite(f["demand"].res).all(1) & np.isfinite(f["wind"].res).all(1) & ~holiday(d[tr])
    for k in ("imports", "demand", "wind"):
        f[k].res = f[k].res[ok]
    f["wind"].predict_level = f["wind"].predict_level[ok]
    return f


RESPONSE = [2023, 2024, 2025]                 # winters with network limits published, so the past margin is complete
Q = np.array([.02, .05, .1, .25, .5, .75, .9])


def response(f):
    """How the day's lowest margin differed from the simulation run with the weather that came, at seven points of the distribution, by winter.
    Tight days were less tight than independent parts imply, because plant and cables respond to the price."""
    rng, out = np.random.default_rng(7), {}
    for w in RESPONSE:
        ref, r = simulate(f, w, rng, only=[w], n=60)
        y = f["y"].reindex(ref)
        k = y.notna().values
        low = (r[w] + BATTERY * f["battery"][w]).min(-1)[k]
        out[w] = np.quantile(low, Q), np.quantile(y[k], Q)
    return out


def respond(low, m, skip=None):
    """Move a simulated daily minimum by the mean difference seen in the other winters."""
    use = [v for w, v in m.items() if w != skip]
    x, y = np.mean([a for a, _ in use], 0), np.mean([b for _, b in use], 0)
    return low + np.interp(low, x, y - x)


def replay():
    f, rng, out = load(), np.random.default_rng(1), {"first": {}, "tight": {}, "very": {}}
    m = response(f)
    for w in WINTERS:
        ref, r = simulate(f, w, rng, skip=w)
        y = f["y"].reindex(ref)
        seen = y.notna().values
        for name, v, fix in (("tight", 5000, True), ("very", 2500, True), ("plain", 5000, False)):
            low = {k: (x + BATTERY * f["battery"][w]).min(-1)[seen] for k, x in r.items()}
            c = np.concatenate([((respond(x, m, w) if fix else x) < v).sum(0) for x in low.values()])
            q = np.quantile(c, [.1, .5, .9])
            out.setdefault(name, {})[w] = dict(actual=int((y < v).sum()), low=float(q[0]), mid=float(q[1]), high=float(q[2]), mean=float(c.mean()), days=int(seen.sum()))
        print(w, out["tight"][w], out["very"][w], flush=True)
    out.pop("first")
    save("replay", out)


def save(key, value):
    p = RES / "winter.json"
    j = json.load(open(p)) if p.exists() else {}
    j[key] = value
    json.dump(j, open(p, "w"), indent=1, default=float)


HOURS_STORED = 1.7                       # energy of the battery fleet in hours of full output: assumption, NESO's 2026 fleet is a mix of one to four hours


def lole(base, power_mw, hours=HOURS_STORED, shift=0.):
    """Expected hours short and MWh not served per winter. base: list of days x histories x hours without batteries."""
    u = [shortage(b + shift, power_mw, hours) for b in base]
    return float(np.mean([(x > 0).sum((0, 2)).mean() for x in u])), float(np.mean([x.sum((0, 2)).mean() for x in u]))


def now(n=TILE):
    w = 2026
    f, rng = load(), np.random.default_rng(3)
    m = response(f)
    ref, r = simulate(f, w, rng, parts=True, n=n)
    B = f["battery"][w]
    ys = sorted(r)
    # shift of each day from the response of earlier winters, applied to all its hours
    low = np.stack([(r[v]["base"] + BATTERY * B).min(-1) for v in ys])                # winters x days x histories
    fixed = respond(low, m)
    d = (fixed - low)[..., None]
    base = [r[v]["base"] + d[k] for k, v in enumerate(ys)]
    stop = [b + np.clip(-r[v]["imports"], 0, None) for b, v in zip(base, ys)]           # exports stopped
    raw_stop = [r[v]["base"] + np.clip(-r[v]["imports"], 0, None) for v in ys]
    out = {"weather_winters": len(ys), "histories": n, "battery_mw": B, "response": {"at": np.round(np.mean([a for a, _ in m.values()], 0)).tolist(), "shift": np.round(np.mean([b - a for a, b in m.values()], 0)).tolist()}}
    c5, c2 = (fixed < 5000), (fixed < 2500)
    sm = lambda x: pd.Series(x).rolling(9, center=True, min_periods=1).mean().round(4).tolist()
    out["days"] = [f"{x:%F}" for x in ref]
    out["tight_by_day"], out["very_by_day"], out["low_by_day"] = sm(c5.mean((0, 2))), sm(c2.mean((0, 2))), sm(np.quantile(fixed, .05, axis=(0, 2)))
    out["mid_by_day"] = sm(np.median(fixed, axis=(0, 2)))
    cnt = c5.sum(1)
    out["tight_days"] = dict(mean=float(cnt.mean()), low=float(np.quantile(cnt, .1)), high=float(np.quantile(cnt, .9)))
    out["very_days"] = dict(mean=float(c2.sum(1).mean()), low=float(np.quantile(c2.sum(1), .1)), high=float(np.quantile(c2.sum(1), .9)))
    out["by_weather"] = [dict(w=v, tight=round(float(cnt[k].mean()), 1), very=round(float(c2[k].sum(0).mean()), 1), worst=round(float(np.median(fixed[k].min(0)))),
                              short=round(float((shortage(stop[k], B, HOURS_STORED) > 0).sum((0, 2)).mean()), 3)) for k, v in enumerate(ys)]
    h, e = lole(base, B)
    h2, e2 = lole(stop, B)
    h3, e3 = lole(raw_stop, B)
    out["short"] = {"market": [h, e], "exports_stopped": [h2, e2], "no_response": [h3, e3]}
    # the operator counts on 6.6 GW from the cables when it matters
    neso = [b + np.clip(6600 - r[v]["imports"], 0, None) for b, v in zip(base, ys)]
    raw_neso = [r[v]["base"] + np.clip(6600 - r[v]["imports"], 0, None) for v in ys]
    out["short"]["cables_6600"], out["short"]["cables_6600_no_response"] = lole(neso, B), lole(raw_neso, B)
    out["short"]["curve"] = [[g, lole([b + np.clip(g - r[v]["imports"], 0, None) for b, v in zip(base, ys)], B)[0]] for g in range(0, 9001, 1000)]
    # MW that could be lost before the standard of three hours a year
    lo, hi = 0., 15000.
    for _ in range(14):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if lole(stop, B, shift=-mid)[0] < 3 else (lo, mid)
    out["mw_to_standard"] = round(lo)
    lo, hi = 0., 15000.
    for _ in range(14):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if lole(raw_stop, B, shift=-mid)[0] < 3 else (lo, mid)
    out["mw_to_standard_no_response"] = round(lo)
    # firm value of each part: the constant output that leaves the tightest hours as frequent as they are
    k = 3 * len(ys) * n
    kth = lambda g: float(np.partition(x := np.concatenate([g(b, r[v]).reshape(-1) for b, v in zip(base, ys)]), k)[k])
    alone = kth(lambda b, q: b - q["imports"])                                          # cables at zero
    # wind is valued with cables at zero, because without the wind the exports of windy days would not happen, and net of what the network cannot carry
    firm = {"wind": alone - kth(lambda b, q: b - q["imports"] - q["wind"] + q["off"]), "imports": kth(lambda b, q: b + np.clip(-q["imports"], 0, None)) - alone}
    peak = np.stack([r[v]["demand"].max((0, 2)) for v in ys])
    dj = ref.month.isin([12, 1, 2])
    stn = float(np.mean([r[v]["stations"][dj].mean() for v in ys]))
    acs = float(np.median(peak))
    hyd = float(f["hydro"][-1][10:14].mean())
    out["firm"] = dict(stations=stn, hydro=hyd, wind=firm["wind"], imports=firm["imports"], battery=BATTERY * B, peak=acs, wind_capacity=float(np.nanmedian(f["cap"][winter_of(f["days"]) == w])),
                       margin=stn + hyd + firm["wind"] + firm["imports"] + BATTERY * B - acs, peak_high=float(np.quantile(peak, .9)))
    # what if: the same draws with one thing changed
    bat = BATTERY * B
    off = lambda v: r[v]["off"]
    cases = {"base": lambda b, v: b, "Two gigawatts of stations lost all winter": lambda b, v: b - 2000, "French cables closed": lambda b, v: b - r[v]["imports"] * .4,
             "All cables at zero": lambda b, v: b - r[v]["imports"], "Exports stopped on tight days": lambda b, v: b + np.clip(-r[v]["imports"], 0, None),
             "No generation locked in the north": lambda b, v: b + off(v), "Demand 3% higher": lambda b, v: b - .03 * r[v]["demand"], "Wind fleet 20% larger, network unchanged": lambda b, v: b + .2 * np.clip(r[v]["wind"] - off(v), 0, None) * (off(v) < 1)}
    out["cases"] = []
    for name, g in cases.items():
        q = np.stack([(g(b, v) + bat).min(-1) for b, v in zip(base, ys)])
        s = [np.clip(-r[v]["imports"], 0, None) if name not in ("All cables at zero", "Exports stopped on tight days") else 0 for v in ys]
        out["cases"].append(dict(name=name, tight=float((q < 5000).sum(1).mean()), very=float((q < 2500).sum(1).mean()), short=lole([g(b, v) + z for b, v, z in zip(base, ys, s)], B)[0]))
    q = np.stack([(b + B).min(-1) for b in base])
    out["cases"].append(dict(name="Batteries doubled", tight=float((q < 5000).sum(1).mean()), very=float((q < 2500).sum(1).mean()), short=lole(stop, 2 * B)[0]))
    save("now", out)
    # one row per day and history for the page: parts in the tightest hour, tens of MW
    j = [(r[v]["base"] + BATTERY * B).argmin(-1)[..., :2] for v in ys]
    pick = lambda a, i: np.take_along_axis(a[:, :2], i[..., None], -1)[..., 0]
    t = np.stack([np.stack([r[v]["stations"][:, :2] + pick(np.broadcast_to(f["hydro"][-1], r[v]["wind"].shape), i) + d[a][:, :2, 0], pick(r[v]["wind"], i), pick(r[v]["imports"], i), pick(r[v]["demand"], i), pick(r[v]["off"], i)], -1)
                  for a, (v, i) in enumerate(zip(ys, j))])
    np.save(OUT / "whatif.npy", np.round(t / 10).astype("<i2"))
    print(json.dumps({k: v for k, v in out.items() if not k.endswith("by_day") and k not in ("days", "by_weather")}, indent=1, default=float))
    print(sorted(out["by_weather"], key=lambda x: -x["tight"])[:8], t.shape)


if __name__ == "__main__":
    {"fit": fit, "replay": replay, "now": now}[sys.argv[1]]()
