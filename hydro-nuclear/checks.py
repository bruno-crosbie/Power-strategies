"""Later checks, made after the test was read. Descriptive only. Writes results/checks.json."""
import json
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
import hydro as Y
import prices as P
from data import CC, DATA, HERE
from nuclear import tstat

out = {}


def stale(c):
    """H3 when the last eight weeks of station weather are missing and replaced by normal weather."""
    s, w = Y.series()[c], Y.states()[c]; wk = w.copy(); wk.index = wk.index - pd.Timedelta(days=2); rows = []
    tn = wk.tabs - wk.t; m = None
    for d in s.dropna().index:
        if d < pd.Timestamp("2025-01-01") or d > wk.index[-1]: continue
        if m is None or (d.month in (1, 7) and d.day <= 7): m = Y.fit3(s, wk, d)
        z = wk.copy(); g = z.index > d - pd.Timedelta(days=56); z.loc[g, "tabs"] = tn[g]; z.loc[g, "p"] = 1.0
        f = Y.run3(m, z, d, s[d]).mean(0); rows += [(c, d + pd.Timedelta(days=4), h, f[h - 1]) for h in (4, 8, 13)]
    return pd.DataFrame(rows, columns=["c", "dec", "h", "S3"])


if __name__ == "__main__":
    # effects before and during the test
    for k, a, b in (("dev", "2019-01-01", "2024-12-31"), ("test", "2025-01-01", "2026-12-31")):
        e, w = P.effects(a, b), P.water(a, b)
        out["effects_" + k] = {z: {"nuc": round(100 * r.nuc, 2), "t": round(r.nuc_t, 1), "r2": round(r.r2, 2)} for z, r in e.iterrows()}
        out["water_" + k] = {z: {q: [round(100 * v[q][0], 1), round(v[q][1], 1)] for q in v if q in ("NO", "SE", "alps")} for z, v in w.items()}
        print(k, "nuclear, % of gas cost per GW", {z: (v["nuc"], v["t"]) for z, v in out["effects_" + k].items()}); print("  water, % of German price per TWh", out["water_" + k])
    # how long a departure from normal lasts
    w, df, _, nucn = P.table(); q = pd.read_parquet(DATA / "prod_daily.parquet")
    dep = {"nuclear": w.nuc - nucn(w.index), "nordic reservoirs": df.nord, "alpine reservoirs": df.alps}
    for n, c in (("german wind", "DE_LU_wind"), ("french demand", "FR_load")):
        x = q[c].where(q[c] > 0).resample("W-SUN").mean().dropna(); A = np.column_stack([np.ones(len(x)), P.season(x.index), np.arange(len(x))]); dep[n] = x - A @ np.linalg.lstsq(A, x, rcond=None)[0]
    out["memory"] = {k: [1.0] + [round(float(x.dropna().autocorr(i)), 3) for i in range(1, 27)] for k, x in dep.items()}
    print("correlation with itself after 1, 4, 13, 26 weeks", {k: [v[i] for i in (1, 4, 13, 26)] for k, v in out["memory"].items()})
    # stale weather
    with ProcessPoolExecutor(4) as ex: s = pd.concat(ex.map(stale, CC))
    o = pd.read_parquet(DATA / "hydro_fc.parquet").merge(s, on=["c", "dec", "h"]).dropna(subset=["actual", "H0", "H3", "S3"]); e = o[["H0", "H3", "S3"]].sub(o.actual, axis=0).abs().mul(100).assign(dec=o.dec, c=o.c)
    m = e.groupby("dec")[["H0", "H3", "S3"]].mean(); out["stale"] = m.mean().round(2).to_dict() | {"t": round(tstat((m.H0 - m.S3).values, 13), 2)}; print("stale weather", out["stale"])
    # a perfect view of nuclear: does it help the price forecast?
    f = pd.read_parquet(DATA / "price_fc.parquet"); fc = pd.read_parquet(DATA / "nuclear_fc.parquet")[["dec", "h", "N2", "actual"]].rename(columns={"actual": "na"})
    f = f.merge(fc, on=["dec", "h"]).dropna(); f = f[f.dec >= "2025"]; mc = w.mc.reindex(f.dec - pd.Timedelta(days=10)).values; ef = P.effects("2019-01-01", "2024-12-31").nuc
    f["PX"] = f.P3 + f.z.map(ef) * (f.na - f.N2) / 1000 * mc; f = f[f.h >= 4]
    r = f[["P0", "P3", "PX"]].sub(f.actual, axis=0).abs().assign(z=f.z).groupby("z").mean().loc[list(P.Z)].round(2); out["perfect"] = r.to_dict("index"); print("with nuclear known exactly\n", r)
    (HERE / "results/checks.json").write_text(json.dumps(out, indent=1))
