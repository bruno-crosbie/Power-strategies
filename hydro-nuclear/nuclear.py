"""French nuclear availability, 1 to 26 weeks ahead, from every version of every outage notice.

Declared outlook, outlook less its past error, and a reactor simulation (RULES.md). Writes data/nuclear_fc.parquet and data/actual.parquet.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
HOR = [1, 2, 4, 8, 13, 26]
DAY = 86400.0
rng = np.random.default_rng(1)


def load():
    n = pd.read_parquet(DATA / "notices.parquet")
    f = json.loads((DATA / "fleet.json").read_text())["reactors"]
    t = lambda s: pd.to_datetime(s, format="%Y-%m-%dT%H:%MZ", utc=True, errors="coerce").astype("datetime64[s, UTC]").astype("int64") / DAY
    units = pd.DataFrame(f)
    units["on"], units["off"] = t(units.from_utc).where(units.from_utc.notna(), -1e9), t(units.to_utc).where(units.to_utc.notna(), 1e9)
    ix = {e: i for i, e in enumerate(units.eic)}
    n = n[n.unit_eic.isin(ix)].copy()
    n["u"] = n.unit_eic.map(ix)
    n["pub"], n["s"], n["e"] = t(n.publication_utc), t(n.start_utc), t(n.end_utc)
    n["cut"] = np.minimum(n.intervals.str.extract(r"/(-?[\d.]+)$")[0].astype(float), units.mw.values[n.u]).clip(0)   # start/end/available/unavailable
    n["live"] = n.status.ne("DISMISSED")
    n["planned"] = n.type.eq("PLANNED")
    return n.dropna(subset=["pub", "s", "e"]).sort_values(["pub", "version"]).reset_index(drop=True), units


def asof(n, d):
    """Latest version of each notice published before day number d."""
    x = n[n.pub < d]
    return x.drop_duplicates("identifier", keep="last")


def fleet(x, units, days):
    """Available MW by day (mean over the day, 24 points replaced by overlap share), largest cut per reactor counts."""
    out = np.zeros((len(units), len(days)))
    x = x[x.live & (x.e > days[0]) & (x.s < days[-1] + 1)]
    for u, s, e, c in zip(x.u, x.s, x.e, x.cut):
        a, b = max(int(s - days[0]), 0), min(int(e - days[0]) + 1, len(days))
        w = np.clip(np.minimum(e, days[a:b] + 1) - np.maximum(s, days[a:b]), 0, 1) * c
        out[u, a:b] = np.maximum(out[u, a:b], w)
    inst = units.mw.values[:, None] * ((units.on.values[:, None] <= days) & (units.off.values[:, None] > days))
    return np.maximum(inst - out, 0), inst


WK = np.arange(1, 27)
B_DUR, B_LEAD = [3, 14, 60, 150], [7, 28, 90]


def weekly(cut, s, e, m0):
    """Mean cut in each of 26 calendar weeks from Monday m0. s and e may be (paths, notices)."""
    w = m0 + 7 * (WK - 1)
    return cut[..., None] * np.clip(np.minimum(e[..., None], w + 7) - np.maximum(s[..., None], w), 0, 7) / 7


def by_unit(x, u, nu):
    """Largest cut of each reactor. x (..., notices, weeks) with notices sorted by reactor u."""
    out = np.zeros(x.shape[:-2] + (nu, x.shape[-1]))
    if len(u):
        st = np.r_[0, np.flatnonzero(np.diff(u)) + 1]
        out[..., u[st], :] = np.maximum.reduceat(x, st, axis=-2)
    return out


def inst(units, m0):
    w = m0 + 7 * (WK - 1)
    return units.mw.values[:, None] * ((units.on.values[:, None] <= w) & (units.off.values[:, None] > w))


def bucket(x, m0):
    dur, on = (x.e - x.s).values, (x.s < m0).values
    lead = np.where(on, x.e - m0, x.s - m0)
    return (x.planned.values * 1000 + on * 100 + np.digitize(dur, B_DUR) * 10 + np.digitize(lead, B_LEAD)).astype(int)


def past(n, units, d):
    """What happened in the next 26 weeks to the notices known on day d, and the cut from notices not yet published."""
    m0 = d + 3
    k, f = asof(n, d), asof(n, d + 7 * 27)
    k = k[k.live & (k.e > m0)]
    g = f.set_index("identifier").loc[k.identifier]
    r = pd.DataFrame({"b": bucket(k, m0), "ds": np.where(k.s.values < m0, 0, g.s.values - k.s.values), "de": g.e.values - k.e.values,
                      "c": np.where(k.cut > 0, g.cut.values / k.cut.clip(lower=1).values, 1).clip(0, 1.5), "ok": g.live.values})
    f = f[f.live & (f.e > m0) & (f.s < m0 + 182)].sort_values("u")
    o = f[f.identifier.isin(k.identifier)]
    allc, old = (by_unit(weekly(z.cut.values, z.s.values, z.e.values, m0), z.u.values, len(units)) for z in (f, o))
    i = inst(units, m0)
    return r, (np.minimum(allc, i) - np.minimum(old, i)).sum(0), (i - np.minimum(allc, i)).sum(0)


def simulate(x, units, m0, pool, new, paths=300):
    x = x[x.live & (x.e > m0) & (x.s < m0 + 260)].sort_values("u")
    b, u = bucket(x, m0), x.u.values
    S, En, C = (np.repeat(v[None].astype(float), paths, 0) for v in (x.s.values, x.e.values, x.cut.values))
    for q in np.unique(b):
        p = pool.get(q)
        if p is None or len(p) < 25:
            p = pool.get(q - q % 10) if pool.get(q - q % 10) is not None else pool[-1]
        j = np.flatnonzero(b == q)
        z = p[rng.integers(0, len(p), (paths, len(j)))]
        S[:, j] += z[..., 0]
        En[:, j] = np.maximum(En[:, j] + z[..., 1], m0 if q % 1000 >= 100 else S[:, j] + 0.05)
        C[:, j] *= z[..., 2] * z[..., 3]
    i = inst(units, m0)
    sim = (i - np.minimum(by_unit(weekly(C, S, En, m0), u, len(units)), i)).sum(1)
    known = sim.mean(0)
    return sim - new[rng.integers(0, len(new), paths)], known


def run(first="2018-01-04", save=True):
    n, units = load()
    last = np.floor(n.pub.max())
    th = lambda s: pd.Timestamp(s, tz="UTC").timestamp() / DAY + 1      # Friday 00:00 after the Thursday
    grid = np.arange(th("2015-07-02"), last + 1.01, 7)
    hist = {}
    for d in grid:
        if d + 7 * 27 <= last:
            hist[d] = past(n, units, d)
    act = {d: h[2] for d, h in hist.items()}
    # actual weeks are also needed after the last complete 26-week window
    fin = asof(n, 1e9); fin = fin[fin.live]
    rows, fan = [], {}
    dec = {}
    for d in grid:
        m0, k = d + 3, asof(n, d)
        z = k[k.live & (k.e > m0) & (k.s < m0 + 182)].sort_values("u")
        i = inst(units, m0)
        dec[d] = (i - np.minimum(by_unit(weekly(z.cut.values, z.s.values, z.e.values, m0), z.u.values, len(units)), i)).sum(0)
        f = fin[(fin.e > m0) & (fin.s < m0 + 182)].sort_values("u")
        a = (i - np.minimum(by_unit(weekly(f.cut.values, f.s.values, f.e.values, m0), f.u.values, len(units)), i)).sum(0)
        a[m0 + 7 * WK > last + 1] = np.nan
        act[d] = a
    for d in grid[grid >= th(first)]:
        m0 = d + 3
        use = [q for q in hist if q + 7 * 27 <= d and q > d - 4 * 365]
        r = pd.concat([hist[q][0] for q in use[::2]])
        v = r[["ds", "de", "c", "ok"]].astype(float).values
        pool = {-1: v}
        bb = r.b.values
        for q in np.unique(bb):
            pool[q] = v[bb == q]
        for q in np.unique(bb - bb % 10):
            pool.setdefault(q, v[bb - bb % 10 == q])
        doy = d % 365.25
        near = [q for q in use if min(abs(q % 365.25 - doy), 365.25 - abs(q % 365.25 - doy)) <= 45]
        new = np.array([hist[q][1] for q in near])
        sim, known = simulate(asof(n, d), units, m0, pool, new)
        N1 = np.empty(26)
        for h in WK:
            q = [p for p in dec if p + 3 + 7 * h <= d and p > d - 3 * 365.25 - 7 * h]
            N1[h - 1] = dec[d][h - 1] - np.mean([dec[p][h - 1] - act[p][h - 1] for p in q])
        p5 = np.percentile(sim, [5, 10, 25, 50, 75, 90, 95], axis=0)
        rows.append(pd.DataFrame({"dec": pd.to_datetime((d - 1) * DAY, unit="s"), "h": WK, "week": pd.to_datetime((m0 + 7 * (WK - 1)) * DAY, unit="s"),
                                  "actual": act[d], "N0": dec[d], "N1": N1, "N2": sim.mean(0), "known": known,
                                  **{f"q{c}": p5[i] for i, c in enumerate([5, 10, 25, 50, 75, 90, 95])}}))
    out = pd.concat(rows, ignore_index=True)
    out["N3"] = (out.N1 + out.N2) / 2
    if save: out.to_parquet(DATA / "nuclear_fc.parquet")
    run.state = n, units, d, pool                       # last decision, for the reactor table
    return out


def reactors():
    """State of every reactor at the last decision, with the declared return and the return seen after similar outages."""
    n, units, d, pool = run.state; k = asof(n, d); k = k[k.live & (k.e > d) & (k.s <= d) & (k.cut > 0)].sort_values("cut"); m0 = d + 3; out = []
    for i, u in units.iterrows():
        r = {"n": u.label, "site": u.site, "mw": int(u.mw), "lat": round(u.lat, 3), "lon": round(u.lon, 3), "av": int(u.mw)}; x = k[k.u == i]
        if u.on > d or u.off <= d: continue
        if len(x):
            z = x.iloc[[-1]]; q = int(bucket(z, m0)[0]); p = pool.get(q); p = p if p is not None and len(p) >= 25 else pool.get(q - q % 10, pool[-1])
            e = np.maximum(z.e.values[0] + p[:, 1], d); day = lambda v: str(pd.Timestamp(v * DAY, unit="s").date())
            r |= {"av": int(u.mw - z.cut.values[0]), "plan": bool(z.planned.values[0]), "since": day(z.s.values[0]), "back": day(z.e.values[0]), "med": day(np.median(e)), "late": day(np.percentile(e, 90)), "like": len(p)}
        out.append(r)
    return out


def tstat(x, lag):
    x = np.asarray(x, float); x = x[~np.isnan(x)]; m = x.mean(); e = x - m
    v = (e @ e + 2 * sum((1 - k / (lag + 1)) * (e[k:] @ e[:-k]) for k in range(1, min(lag, len(x) - 1) + 1))) / len(x)
    return m / np.sqrt(v / len(x))


def score(o, a, b, cols=("N0", "N1", "N2", "N3")):
    x = o[(o.dec >= a) & (o.dec < b) & o.actual.notna()]
    e = x[list(cols)].sub(x.actual, axis=0).abs().assign(h=x.h, dec=x.dec)
    t = e[e.h.isin(HOR)].groupby("h")[list(cols)].mean() / 1000
    m = e[e.h.isin([4, 8, 13])].groupby("dec")[list(cols)].mean() / 1000
    return t, m


if __name__ == "__main__":
    o = run() if "score" not in sys.argv else pd.read_parquet(DATA / "nuclear_fc.parquet")
    t, m = score(o, "2019-01-01", "2024-07-01")
    print("development, mean absolute error GW\n", t.round(2), "\n", m.mean().round(3))
    x = o[(o.dec >= "2019") & (o.dec < "2024-07") & o.actual.notna()]
    print("share inside 80% range", ((x.actual >= x.q10) & (x.actual <= x.q90)).groupby(x.h).mean()[HOR].round(2).to_dict(), "bias declared", ((x.N0 - x.actual) / 1000).groupby(x.h).mean()[HOR].round(2).to_dict())
    if "test" in sys.argv:
        best = m.mean().idxmin()
        t, m = score(o, "2025-01-01", "2027-01-01")
        d = m.N0 - m[best]
        print("TEST\n", t.round(2), "\n", m.mean().round(3), "\nselected", best, "gain %.1f%%" % (100 * d.mean() / m.N0.mean()), "t %.2f" % tstat(d, 13))
        x = o[(o.dec >= "2025") & o.actual.notna()]
        print("share inside 80% range", ((x.actual >= x.q10) & (x.actual <= x.q90)).groupby(x.h).mean()[HOR].round(2).to_dict(), "bias declared", ((x.N0 - x.actual) / 1000).groupby(x.h).mean()[HOR].round(2).to_dict())
