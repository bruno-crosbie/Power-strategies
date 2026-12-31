"""Backtest data of the page: docs/hydro-nuclear/data/study.json. No market price is written, only errors, ratios and shares of gas cost."""
import json
import numpy as np
import pandas as pd
import hydro as Y
import nuclear as N
import prices as P
import trade as T
from data import CC, DATA, HERE
from live import NAME

r = lambda v, k=0: [None if pd.isna(x) else round(float(x), k) if k else int(round(float(x))) for x in v]
o = pd.read_parquet(DATA / "nuclear_fc.parquet"); h = pd.read_parquet(DATA / "hydro_fc.parquet"); f = pd.read_parquet(DATA / "price_fc.parquet"); chk = json.loads((HERE / "results/checks.json").read_text())
PER = {"dev": ("2019-01-01", "2024-07-01"), "test": ("2025-01-01", "2027-01-01")}
d = {}

n = {}
for k, (a, b) in PER.items():
    t, m = N.score(o, a, b, ("N0", "N1", "N2")); x = o[(o.dec >= a) & (o.dec < b) & o.actual.notna()]
    n[k] = {"h": N.HOR, **{c: r(t[c], 2) for c in t}, "mean": r(m.mean(), 2), "bias": r(((x.N0 - x.actual) / 1000).groupby(x.h).mean()[N.HOR], 2), "t": round(N.tstat(m.N0 - m.N2, 13), 1), "t1": round(N.tstat(m.N1 - m.N2, 13), 1), "in80": r(((x.actual >= x.q10) & (x.actual <= x.q90)).groupby(x.h).mean()[N.HOR] * 100)}
dec = sorted(o.dec.unique())[::2]; dec = [q for q in dec if q >= pd.Timestamp("2019-01-01")]; g = {k: v for k, v in o.groupby("dec")}
n["frames"] = [[str(q.date()), *(r(g[q][c] / 100) for c in ("N0", "N2", "q10", "q90"))] for q in dec]                 # units of 0.1 GW
a = pd.read_parquet(DATA / "actual.parquet").avail.resample("W-SUN").mean() / 100; a.index = a.index - pd.Timedelta(days=6); a = a["2018-12-31":]; n["w0"], n["actual"] = str(a.index[0].date()), r(a)
x = o[(o.dec >= "2019") & (o.dec < "2027") & o.actual.notna()]; q = x[x.h == 13].set_index("dec"); n["split"] = [str(q.index[0].date())]
q = x[x.h.isin(N.HOR)]; n["why"] = {"h": N.HOR, "slip": r(((q.N0 - q.known) / 1000).groupby(q.h).mean(), 2), "new": r(((q.known - q.N2) / 1000).groupby(q.h).mean(), 2)}
d["nuclear"] = n

s = Y.series(); hy = {"cc": CC, "name": NAME, "series": {}, "norm": {}, "frames": {}}
for c in CC:
    z = s[c]["2018-01-01":]; hy["series"][c] = {"w0": str(z.index[0].date()), "v": r(z * 100, 1)}
    z = s[c][:"2024"].dropna(); w = np.minimum((z.index.dayofyear - 1) // 7, 51); u = z.groupby(w); hy["norm"][c] = [r(u.min() * 100), r(u.mean() * 100, 1), r(u.max() * 100)]
    z = h[(h.c == c) & (h.dec >= "2019")]; dd = sorted(z.dec.unique())[::6]; hy["frames"][c] = [[str((q - pd.Timedelta(days=4)).date()), r(z[z.dec == q].sort_values("h").H3 * 100, 1), r(z[z.dec == q].sort_values("h").H0 * 100, 1)] for q in dd]
for k, (a_, b) in PER.items():
    t, c, m = Y.score(h, a_, b); hy[k] = {"h": N.HOR, "H0": r(t.H0, 2), "H3": r(t.H3, 2), "c": {i: r(c.loc[i, ["H0", "H3"]], 2) for i in CC}, "mean": r(c.mean()[["H0", "H3"]], 2), "t": round(N.tstat(m.H0 - m.H3, 13), 1)}
hy["stale"] = chk["stale"]; d["hydro"] = hy
cap = pd.read_csv(DATA / "capacity.csv", index_col=0).iloc[:, 0]; hy["cap"] = {c: round(float(cap[c]), 1) for c in CC}

e, w = P.effects("2019-01-01", "2026-12-31"), P.water("2019-01-01", "2026-12-31")
d["effects"] = {"all": {z: [round(100 * v.nuc, 2), round(v.nuc_t, 1)] for z, v in e.iterrows()}, "dev": chk["effects_dev"], "test": chk["effects_test"], "wall": {z: {k: [round(100 * v[k][0], 1), round(v[k][1], 1)] for k in v if k in ("NO", "SE", "alps")} for z, v in w.items()}, "wdev": chk["water_dev"], "wtest": chk["water_test"]}
wk, df, _, nn = P.table(); z = pd.DataFrame({"x": df.NO.copy()}); z.index = z.index - pd.Timedelta(days=3); z["y"] = (wk.NO1 / wk.DE).where(wk.DE > 15).clip(0, 3) * 100; z = z.dropna()
d["scatter"] = [[round(a, 1), int(round(b)), i.year, str(i.date())] for i, (a, b) in zip(z.index, z.values)]
d["memory"] = chk["memory"]
sc = {}
for k, (a_, b) in {"dev": ("2021-01-01", "2024-09-20"), "test": ("2025-01-01", "2027-01-01")}.items():
    t = P.score(f, a_, b)[0]; sc[k] = {z: [round(t.loc[z, "gain%"], 1), round(t.loc[z, "t"], 1)] for z in t.index}
d["price"] = sc; d["perfect"] = {z: [round(100 * (1 - v["P3"] / v["P0"]), 1), round(100 * (1 - v["PX"] / v["P0"]), 1)] for z, v in chk["perfect"].items()}
tr = T.run(); d["trades"] = {k: T.table(tr, *p).reset_index().values.tolist() for k, p in {"dev": ("2018", "2024-12-31"), "test": ("2025", "2027")}.items()}
z = Y.states()["NO"][:"2018"]; q = np.minimum((z.index.dayofyear - 1) // 7, 51); sn = z.store.groupby(q).mean(); d["year"] = {"snow": r(sn / sn.max() * 100), "temp": r((z.tabs).groupby(q).mean(), 1), "level": hy["norm"]["NO"][1]}
d["nnorm"] = r(nn(pd.date_range("2026-01-05", periods=52, freq="7D")), 1); d["fuel"] = {"date": "7 December 2026", "gas": round(float(pd.read_parquet(DATA / "fuel.parquet").ttf.iloc[-1])), "co2": round(float(pd.read_parquet(DATA / "fuel.parquet").eua.iloc[-1])), "de": round(float((wk.DE / wk.mc)["2025":].mean()), 2)}
out = HERE.parent / "docs/hydro-nuclear/data"; out.mkdir(parents=True, exist_ok=True); p = out / "study.json"; p.write_text(json.dumps(d, separators=(",", ":"), allow_nan=False)); print(p.stat().st_size)
(HERE / "results/summary.json").write_text(json.dumps({k: v for k, v in d.items() if k not in ("scatter", "memory")} | {"nuclear": {k: n[k] for k in ("dev", "test", "why")}, "hydro": {k: hy[k] for k in ("dev", "test", "stale")}}, indent=1))
print(json.dumps(n["test"]), json.dumps(n["dev"]), n["why"]); print(hy["test"], hy["dev"]["mean"]); print(d["effects"]["all"], d["effects"]["wall"]); print(d["price"], d["perfect"], d["trades"])
