"""python study.py fit | score | again"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

import model as M

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent
D, R = ROOT / "data", ROOT / "results"
RUNS = {2025: [2023, 2024], 2026: [2024, 2025]}
SEED = 7
Z = M.Z


def load():
    return pd.read_parquet(D / "table.parquet")


def part(x, years, fit_years):
    op = M.outer(x, fit_years)
    ok = M.ready(x, op) & np.isin(x.index.year, years)
    return x[ok], op[ok]


def fixed_flows(x, op, q):
    """Average flow by month and hour of the linked model."""
    P, FL, FO, *_ = M.clear(M.Inputs(x, op), q)
    t = x.index.tz_convert("Europe/Brussels")
    return pd.DataFrame(np.column_stack([FL, FO])).groupby([t.month, t.hour]).mean()


def cut(avg, x):
    """A change that replaces every cable by a fixed flow."""
    t = x.index.tz_convert("Europe/Brussels")
    F = avg.reindex(pd.MultiIndex.from_arrays([t.month, t.hour])).to_numpy()
    n = len(M.LINKS)

    def change(d, v, P):
        for j in range(n):
            d["net"][:, M.LA[j]] -= F[:, j]
            d["net"][:, M.LB[j]] += F[:, j]
        for j in range(len(M.OUT)):
            d["net"][:, M.OZ[j]] -= F[:, n + j]
        d["lk"][:] = 0.
        d["ox"][:, :, :2] = 0.
    return change


def stats(p, a):
    k = np.isfinite(p) & np.isfinite(a)
    e = (p - a)[k]
    return dict(mae=float(np.abs(e).mean()), r2=float(1 - (e ** 2).sum() / ((a[k] - a[k].mean()) ** 2).sum()), bias=float(e.mean()), hours=int(k.sum()))


def features(x, op):
    h = x.index.tz_convert("Europe/Brussels")
    f = {}
    for z in Z:
        l = x.GB_demand if z == "GB" else x[z + "_load"]
        s = 0 if z == "GB" else x[z + "_sun"]
        f[z + "l"], f[z + "w"], f[z + "s"] = l, x[z + "_wind"], s
        f[z + "rg"] = (l - x[z + "_wind"] - s * (2.4 if z == "NL" else 1)) * x.Fg
    for c in ("Fg", "Fc", "Fl", "GB_F", "FR_nuc", "BE_nuc", "GB_nuclear", "FR_run", "FR_res", "DE_hdd", "FR_hdd", "cap_GBFR", "cap_GBBE", "cap_GBNL"):
        f[c] = x[c]
    f = pd.DataFrame(f, x.index)
    f = f.join(op)
    for i in range(24):
        f[f"h{i}"] = (h.hour == i) * x.Fg
    f["we"] = (h.dayofweek >= 5) * x.Fg
    return f.astype(float)


def fit():
    x = load()
    for year, fy in RUNS.items():
        a, op = part(x, fy, fy)
        q = M.fit(a, op, days=200, seed=SEED)
        avg = fixed_flows(a, op, q)
        out = {"linked": q.tolist()}
        q2 = fit_cut(a, op, avg)
        out["cut"] = q2.tolist()
        json.dump(out, open(D / f"q_{year}.json", "w"))
        avg.to_pickle(D / f"avg_{year}.pkl")
        print(year, "fitted", flush=True)
    pd.DataFrame({y: json.load(open(D / f"q_{y}.json"))["linked"] for y in RUNS}, M.NAMES).assign(start=M.START).round(4).to_csv(R / "parameters.csv", index_label="name")


def fit_cut(a, op, avg):
    """The same fit with every cable fixed."""
    keep = M.clear

    def clear(I, q, change=None, rounds=14):
        return keep(I, q, cut(avg, I.x), rounds)
    M.clear = clear
    try:
        return M.fit(a, op, days=200, seed=SEED, flow=0., fixed=[n for n in M.NAMES if n.startswith(("c_", "d_")) or n in ("wi", "wgb", "we", "cap_s")])
    finally:
        M.clear = keep


def predict():
    """Hourly model results and comparison models for the test years."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    x, res = load(), []
    for year, fy in RUNS.items():
        q = json.load(open(D / f"q_{year}.json"))
        avg = pd.read_pickle(D / f"avg_{year}.pkl")
        tr, otr = part(x, fy, fy)
        te, ote = part(x, [year], fy)
        I = M.Inputs(te, ote)
        f = M.frame(I, M.clear(I, q["linked"]))
        P = M.clear(I, q["cut"], cut(avg, te))[0]
        A, B = features(tr, otr), features(te, ote)
        for i, z in enumerate(Z):
            f["cut_" + z] = P[:, i]
            y = tr["P_" + z]
            k = y.notna() & A.notna().all(axis=1)
            r = make_pipeline(StandardScaler(), Ridge(10.)).fit(A[k], y[k])
            f["lin_" + z] = r.predict(B.fillna(0))
            g = HistGradientBoostingRegressor(max_iter=300, learning_rate=.06, max_leaf_nodes=24, min_samples_leaf=40, random_state=0).fit(A[k], y[k])
            f["tree_" + z] = g.predict(B)
            c = "GB_F" if z == "GB" else "Fg"
            X = np.column_stack([tr[c], np.ones(len(tr))])[k]
            b = plain(X, y[k].values)
            f["gas_" + z] = b[0] * te[c] + b[1]
            f["real_" + z] = te["P_" + z]
        res.append(f)
        print(year, len(f), "hours", flush=True)
    f = pd.concat(res)
    f.to_parquet(D / "test.parquet")
    return f


def plain(X, y):
    """Least absolute deviation line."""
    b = np.linalg.lstsq(X, y, rcond=None)[0]
    for _ in range(50):
        w = 1 / np.maximum(np.abs(y - X @ b), 1.)
        b = np.linalg.solve((X * w[:, None]).T @ X, (X * w[:, None]).T @ y)
    return b


def score(again=False):
    x, f = load(), pd.read_parquet(D / "test.parquet") if again else predict()
    x = x.reindex(f.index)
    out = {"prices": {}, "flows": {}, "years": {}}
    for z in Z:
        a = f["real_" + z].values
        out["prices"][z] = {n: stats(f[c].values, a) for n, c in (("linked", z), ("cut", "cut_" + z), ("regression", "lin_" + z), ("trees", "tree_" + z), ("gas_plant", "gas_" + z))}
        for y in RUNS:
            g = f.index.year == y
            out["years"].setdefault(str(y), {})[z] = {n: stats(f[c].values[g], a[g]) for n, c in (("linked", z), ("cut", "cut_" + z), ("regression", "lin_" + z), ("trees", "tree_" + z), ("gas_plant", "gas_" + z))}
    fr = f.f_FRBE + f.f_FRDE + f.f_FRES + f.f_FRIT_NORD + f.f_FRCH - f.f_GBFR
    real = x.act_FRCORE + x.act_FRES + x.act_FRIT + x.act_FRCH + x.act_FRGB
    for n, m, r, cap in (("France to all neighbours", -fr, -real, 15.), ("France to GB", f.f_GBFR, x.act_GBFR, x.cap_GBFR), ("Belgium to GB", f.f_GBBE, x.act_GBBE, x.cap_GBBE), ("Netherlands to GB", f.f_GBNL, x.act_GBNL, x.cap_GBNL)):
        k = r.notna() & m.notna()
        b = k & (r.abs() > .1 * cap)
        out["flows"][n] = dict(corr=float(np.corrcoef(m[k], r[k])[0, 1]), right=float((np.sign(m[b]) == np.sign(r[b])).mean()), model=float(m[k].mean()), real=float(r[k].mean()), hours=int(b.sum()))
    d = x.day.values
    for a, cols, _ in M.FLOW:
        if a in M.DAILY or a in ("act_FRES", "act_FRIT", "act_FRCH", "act_FRCORE", "act_GBNO", "act_GBDK", "act_GBIE"):
            m, r = f[cols].sum(axis=1).groupby(d).mean(), (x[a] * M.SIGN.get(a, 1.)).groupby(d).mean()
            k = r.notna()
            out["flows"]["daily " + a[4:]] = dict(corr=float(np.corrcoef(m[k], r[k])[0, 1]), model=float(m[k].mean()), real=float(r[k].mean()))
    out["whatif"] = whatif(x, f)
    avg = lambda n: float(np.mean([out["prices"][z][n]["mae"] for z in Z]))
    w = out["whatif"]
    good = [z for z in Z if np.sign(w[z]["real"]) == np.sign(w[z]["model"]) and w[z]["low"] <= w[z]["model"] <= w[z]["high"]]
    main = ["France to all neighbours", "France to GB", "Belgium to GB", "Netherlands to GB"]
    out["average"] = {n: avg(n) for n in ("linked", "cut", "regression", "trees", "gas_plant")}
    out["marks"] = {
        "1 prices": all(out["prices"][z]["linked"]["r2"] >= .60 and out["prices"][z]["linked"]["mae"] <= .8 * out["prices"][z]["gas_plant"]["mae"] for z in Z),
        "2 regression": avg("linked") < avg("regression"),
        "3 flows": all(out["flows"][n]["corr"] >= .5 and out["flows"][n]["right"] >= .7 for n in main),
        "4 links": avg("linked") <= .95 * avg("cut"),
        "5 what-if": len(good) >= 4}
    json.dump(out, open(R / "score.json", "w"), indent=1)
    show(out)


def bump(year, col, gw):
    """Change of the five prices when an input moves by gw."""
    x = load()
    fy = RUNS[year]
    te, ote = part(x, [year], fy)
    q = json.load(open(D / f"q_{year}.json"))["linked"]
    a = M.clear(M.Inputs(te, ote), q)[0]
    te = te.copy()
    te[col] = te[col] + gw
    return pd.DataFrame(M.clear(M.Inputs(te, ote), q)[0] - a, te.index, Z)


def whatif(x, f):
    """Response to 1 GW less French nuclear: weekly changes in reality, and the model."""
    m = pd.concat([bump(y, "FR_nuc", -2.) / 2. for y in RUNS])              # rise per GW lost
    c = {"nuc": x.FR_nuc, "Fg": x.Fg, "Fc": x.Fc, "be": x.BE_nuc, "run": x.FR_run + x.FR_res}
    for z in Z:
        c["l" + z] = x.GB_demand if z == "GB" else x[z + "_load"]
        c["w" + z] = x[z + "_wind"]
        if z not in ("GB", "NL"):
            c["s" + z] = x[z + "_sun"]
    X = pd.DataFrame(c).resample("W").mean().diff()
    out = {}
    for z in Z:
        y = f["real_" + z].resample("W").mean().diff()
        k = X.notna().all(axis=1) & y.notna()
        A = np.column_stack([np.ones(k.sum()), X[k]])
        b, *_ = np.linalg.lstsq(A, y[k].values, rcond=None)
        e = y[k].values - A @ b
        G = np.linalg.inv(A.T @ A)
        V = G @ (A * e[:, None] ** 2).T @ A @ G * k.sum() / (k.sum() - A.shape[1])
        se = np.sqrt(V[1, 1])
        out[z] = dict(real=float(-b[1]), low=float(-b[1] - 1.96 * se), high=float(-b[1] + 1.96 * se), model=float(m[z].mean()), weeks=int(k.sum()))
    return out


def show(o):
    print("MAE  ", {n: round(v, 2) for n, v in o["average"].items()})
    for z in Z:
        print(z, " ".join(f"{n} {v['mae']:.1f}/{v['r2']:.2f}" for n, v in o["prices"][z].items()), "bias", round(o["prices"][z]["linked"]["bias"], 1))
    for y, d in o["years"].items():
        print(y, " | ".join(f"{z} " + " ".join(f"{v['mae']:.1f}/{v['r2']:.2f}" for v in d[z].values()) for z in Z))
    for n, v in o["flows"].items():
        print(n, {k: round(w, 2) for k, w in v.items()})
    for z, v in o["whatif"].items():
        print("1 GW less French nuclear", z, {k: round(w, 2) for k, w in v.items()})
    print(o["marks"])


if __name__ == "__main__":
    {"fit": fit, "score": score, "again": lambda: score(True)}[sys.argv[1]]()
