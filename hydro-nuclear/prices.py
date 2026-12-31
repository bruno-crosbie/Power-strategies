"""Weekly prices: what nuclear and reservoirs are worth, whether they help a forecast weeks ahead, and at what time scale they act."""
import sys
import numpy as np
import pandas as pd
from data import CC, DATA
from nuclear import tstat

Z = {"FR": "FR", "DE": "DE_LU", "CH": "CH", "NO1": "NO_1", "SE3": "SE_3", "GB": "GB", "BE": "BE", "NL": "NL", "AT": "AT", "ITN": "IT_NORD"}
HP = [1, 2, 4, 8, 13]
NORD, ALPS = ["NO", "SE", "FI"], ["CH", "AT", "FR", "IT"]


def weekly():
    p = pd.read_parquet(DATA / "price_daily.parquet"); q = pd.read_parquet(DATA / "prod_daily.parquet"); f = pd.read_parquet(DATA / "fuel.parquet")
    q = q.where(q != 0)
    d = pd.DataFrame({k: p[v] for k, v in Z.items()})
    f["mc"] = f.ttf / .5 + .202 / .5 * f.eua                      # EUR/MWh of a 50% gas plant
    d["GB"] = d.GB / pd.Series(np.interp(d.index.year + d.index.dayofyear / 365, [2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026, 2027], [.875, .87, .885, .85, .875, .855, .84, .865, .87]), d.index)
    d["mc"], d["ttf"] = f.mc, f.ttf
    for z in ("FR", "DE_LU", "BE", "NL", "IT_NORD"):
        d["rd_" + z] = (q[f"{z}_load"] - q[f"{z}_wind"].fillna(0) - q[f"{z}_solar"].fillna(0)) / 1000
    d["wind_N"] = (q.DK_1_wind.fillna(0) + q.FI_wind.fillna(0)) / 1000
    w = d.resample("W-SUN").mean(); n = d.FR.resample("W-SUN").count(); w = w[n >= 7]; w.index = w.index - pd.Timedelta(days=6)      # Monday of the week
    a = pd.read_parquet(DATA / "actual.parquet").avail.resample("W-SUN").mean() / 1000; a.index = a.index - pd.Timedelta(days=6)
    w["nuc"] = a
    return w


def season(i, k=2):
    ph = 2 * np.pi * pd.DatetimeIndex(i).dayofyear.values / 365.25
    return np.column_stack([g(j * ph) for j in range(1, k + 1) for g in (np.sin, np.cos)])


def deficits():
    """Reservoir shortfall against normal in TWh at each decision, from the forecast file (normal uses past years only)."""
    o = pd.read_parquet(DATA / "hydro_fc.parquet"); cap = pd.read_csv(DATA / "capacity.csv", index_col=0).iloc[:, 0]
    import hydro
    s = hydro.series(); out = {}
    for c in CC:
        x = s[c].dropna(); v = {}
        for y in range(2018, 2027):
            for half in (1, 7):
                d0 = pd.Timestamp(y, half, 1); nm = hydro.normal(x, d0); ii = x[d0: d0 + pd.DateOffset(months=6) - pd.Timedelta(days=1)].index
                if len(ii): v.update(zip(ii, (nm(ii) - x[ii].values) * cap[c]))
        out[c] = pd.Series(v)
    f = pd.DataFrame(out); f.index = f.index + pd.Timedelta(days=4)      # Thursday on which it is known
    f = f.ffill(limit=12)
    f["nord"], f["alps"] = f[NORD].sum(axis=1), f[ALPS].sum(axis=1)
    return f


def table():
    w, df = weekly(), deficits(); fc = pd.read_parquet(DATA / "nuclear_fc.parquet")
    nn = w.nuc.copy(); clim = {}
    for y in range(2018, 2027):                                          # normal availability from earlier years
        x = nn[: f"{y - 1}-12-31"].dropna(); x = x[-3 * 52:]; b = np.linalg.lstsq(np.column_stack([np.ones(len(x)), season(x.index)]), x.values, rcond=None)[0]; clim[y] = b
    nucn = lambda i: np.array([np.r_[1, season([t])[0]] @ clim[min(max(t.year, 2018), 2026)] for t in pd.DatetimeIndex(i)])
    return w, df, fc, nucn


def fit(X, y, lam=.01):
    m, s = X.mean(0), X.std(0) + 1e-9; A = (X - m) / s; b = np.linalg.solve(A.T @ A + lam * len(y) * np.eye(A.shape[1]), A.T @ (y - y.mean())) / s
    return b, y.mean() - b @ m


def hydro_change(dec):
    """Expected change in the shortfall from now to 1..26 weeks ahead (TWh), from the snow and water balance."""
    o = pd.read_parquet(DATA / "hydro_fc.parquet"); cap = pd.read_csv(DATA / "capacity.csv", index_col=0).iloc[:, 0]
    o["x"] = (o.H0 - o.H3) * o.c.map(cap)          # below the usual change from here = a growing shortfall
    g = o.assign(g=o.c.where(o.c.isin(NORD), "alps")).groupby(["g", "dec", "h"]).x.sum().unstack()
    return {k: g.loc[k].reindex(dec).ffill(limit=12) for k in ("NO", "SE", "alps")}


WATER = {"NO1": ["NO"], "SE3": ["NO", "SE"], "CH": ["alps"], "AT": ["alps"], "FR": ["alps"], "ITN": ["alps"]}


def hac(X, y, L=8):
    inv = np.linalg.pinv(X.T @ X); b = inv @ X.T @ y; e = y - X @ b; g = X * e[:, None]
    V = g.T @ g + sum((1 - k / (L + 1)) * (g[k:].T @ g[:-k] + g[:-k].T @ g[k:]) for k in range(1, L + 1))
    return b, np.sqrt(np.diag(inv @ V @ inv)), 1 - e.var() / y.var()


def water(a, b):
    """Price as a multiple of the German price, per TWh of reservoir shortfall. Reservoirs set the gap to Germany, so the German price is the yardstick."""
    w, df, _, _ = table(); d = df.copy(); d.index = d.index - pd.Timedelta(days=3); d = d.reindex(w.index); out = {}
    for z, keys in WATER.items():
        X = pd.concat([d[keys], w.wind_N if z in ("NO1", "SE3") else w.rd_DE_LU, pd.DataFrame(season(w.index), w.index)], axis=1); X.insert(0, "one", 1.0)
        y = (w[z] / w.DE).where(w.DE > 15).clip(0, 3); k = (X.notna().all(axis=1) & y.notna() & (X.index >= a) & (X.index <= b)).values
        be, se, r2 = hac(X.values[k], y.values[k]); out[z] = {q: (be[i + 1], be[i + 1] / se[i + 1]) for i, q in enumerate(keys)} | {"r2": r2, "n": int(k.sum())}
    return out


def forecasts(first="2021-01-07", lam=10., save=True):
    """P0: price now, gas cost and season. P1 to P3 add effect x expected change in nuclear and in the reservoir shortfall. Effects come from same-week regressions on earlier weeks."""
    w, df, fc, nucn = table(); rows = []
    dec = df.index[df.index >= "2019-02-07"]; piv = fc.pivot(index="dec", columns="h", values="N2") / 1000; dh = hydro_change(dec)
    back = dec - pd.Timedelta(days=10); mc = w.mc.reindex(back).values
    nowa = (w.nuc - pd.Series(nucn(w.index), w.index)).reindex(back).values
    eff, wat = {}, {}
    for d in dec[dec >= first]:
        if (d.year, d.quarter) not in eff: eff[d.year, d.quarter] = effects(str((d - pd.DateOffset(years=4)).date()), str((d - pd.Timedelta(days=7)).date()))
        if (d.year, d.quarter) not in wat: wat[d.year, d.quarter] = water("2019-01-01", str((d - pd.Timedelta(days=7)).date()))
    de = w.DE.rolling(4).mean().reindex(back).values
    for z in Z:
        hr = w[z] / w.mc; st = np.column_stack([hr.rolling(4).mean().reindex(back).values, hr.reindex(back).values]); r0 = st[:, 1]
        for h in HP:
            tg = dec + pd.Timedelta(days=4 + 7 * (h - 1)); y = w[z].reindex(tg).values / mc
            X = np.column_stack([st, season(tg) - season(dec), 30 / mc]); dn = piv[h].reindex(dec).values - nucn(tg) - nowa
            ok = ~np.isnan(X).any(1) & ~np.isnan(y); out = {k: np.full(len(dec), np.nan) for k in ("P0", "P1", "P2", "P3")}
            for j in np.flatnonzero(dec >= first):
                tr = ok & (tg + pd.Timedelta(days=7) <= dec[j]) & (dec > dec[j] - pd.DateOffset(years=4))
                if np.isnan(X[j]).any() or tr.sum() < 80: continue
                b, c = fit(X[tr], (y - r0)[tr], lam); e = eff[dec[j].year, dec[j].quarter].loc[z]
                base = r0[j] + c + X[j] @ b; wz = wat[dec[j].year, dec[j].quarter].get(z, {})
                n_, h_ = e.nuc * dn[j], sum(wz[k][0] * dh[k][h].values[j] for k in WATER.get(z, [])) * de[j] / mc[j]
                out["P0"][j], out["P1"][j], out["P2"][j], out["P3"][j] = (q * mc[j] for q in (base, base + n_, base + h_, base + n_ + h_))
            rows.append(pd.DataFrame({"z": z, "h": h, "dec": dec, "week": tg, "actual": w[z].reindex(tg).values, "last": w[z].reindex(back).values, **out}))
    o = pd.concat(rows, ignore_index=True)
    if save: o.to_parquet(DATA / "price_fc.parquet")
    return o


def score(o, a, b):
    x = o[(o.dec >= a) & (o.dec < b)].dropna(); c = ["last", "P0", "P1", "P2", "P3"]
    e = x[c].sub(x.actual, axis=0).abs().assign(z=x.z, h=x.h, dec=x.dec); u = e[e.h >= 4]
    t = u.groupby("z")[c].mean(); m = u.groupby(["z", "dec"])[c].mean()
    t["gain%"] = 100 * (1 - t.P3 / t.P0); t["t"] = [tstat((m.loc[z].P0 - m.loc[z].P3).values, 13) for z in t.index]
    return t.loc[list(Z)], e.groupby(["z", "h"])[c].mean()


def effects(a, b):
    """Same-week effect per GW of nuclear and per TWh of reservoir shortfall, as a share of gas cost, with wind, sun and demand held."""
    w, df, _, nucn = table(); d = df.copy(); d.index = d.index - pd.Timedelta(days=3)       # shortfall of Sunday applies to the following week
    X = pd.DataFrame({"nuc": w.nuc - nucn(w.index), "nord": d.nord, "alps": d.alps}).reindex(w.index); out = []
    ctl = {"FR": ["rd_FR", "rd_DE_LU"], "DE": ["rd_DE_LU", "rd_FR"], "CH": ["rd_FR", "rd_DE_LU"], "NO1": ["rd_DE_LU", "wind_N"], "SE3": ["rd_DE_LU", "wind_N"], "GB": ["rd_FR", "rd_DE_LU"], "BE": ["rd_BE", "rd_FR", "rd_DE_LU"], "NL": ["rd_NL", "rd_DE_LU"], "AT": ["rd_DE_LU", "rd_FR"], "ITN": ["rd_IT_NORD", "rd_FR"]}
    for z in Z:
        yr = pd.get_dummies(w.index.year).set_index(w.index).astype(float).iloc[:, 1:]; yr.columns = [f"y{c}" for c in yr]
        D = pd.concat([X, w[ctl[z]], pd.DataFrame(season(w.index), w.index, columns=list("abcd")), yr, (w[z] / w.mc).rename("y")], axis=1)[a:b].dropna()
        A = D.drop(columns="y"); A = A.loc[:, A.std() > 0]; A.insert(0, "one", 1.0); y = D.y.values; A_, inv = A.values, np.linalg.pinv(A.values.T @ A.values); be = inv @ A_.T @ y; e = y - A_ @ be
        g = A_ * e[:, None]; L = 8; V = g.T @ g + sum((1 - k / (L + 1)) * (g[k:].T @ g[:-k] + g[:-k].T @ g[k:]) for k in range(1, L + 1)); se = np.sqrt(np.diag(inv @ V @ inv))
        r = {"z": z, "n": len(D), "r2": 1 - e.var() / y.var()}
        for k in ("nuc", "nord", "alps"):
            j = list(A).index(k); r[k], r[k + "_t"] = be[j], be[j] / se[j]
        out.append(r)
    return pd.DataFrame(out).set_index("z")


if __name__ == "__main__":
    pd.set_option("display.width", 200)
    print("effects 2019-2024, share of gas cost per GW / per TWh\n", effects("2019-01-01", "2024-12-31").round(4))
    print("water, multiple of the German price per TWh short, 2019-2024\n", water("2019-01-01", "2024-12-31"))
    o = forecasts() if "score" not in sys.argv else pd.read_parquet(DATA / "price_fc.parquet")
    print("development 2021 to mid-2024\n", score(o, "2021-01-01", "2024-09-20")[0].round(2))
    if "test" in sys.argv:
        print("TEST\n", score(o, "2025-01-01", "2027-01-01")[0].round(2))
