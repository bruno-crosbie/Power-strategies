"""Data for docs/europe-model: typical days, parameters, standard what-if cases and test results.

  python export.py

Published values are model inputs and results averaged over several days, or statistics. Raw prices are not stored in this repository.
"""
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

import model as M
import study as S

warnings.filterwarnings("ignore")
OUT = S.ROOT.parent / "docs" / "europe-model" / "data"
Z = M.Z
GBCO2 = 15.6                                                                    # EUR per MWh of gas, UK carbon part of GB_F, about constant in 2026


def r(a, n=3):
    a = np.round(np.asarray(a, float), n)
    return float(a[0]) if a.ndim == 1 and np.ptp(a) < 10 ** -n * 2 else a.tolist()


def scaled(te, gas=0., wind=0.):
    """Inputs with a changed gas price or wind everywhere, for the regression of the markets around the five."""
    t = te.copy()
    t["Fg"] += t.ttf / .901 * gas
    for c in t:
        if c.endswith("_wind"):
            t[c] = t[c] * (1 + wind)
    return t


def days(x, q):
    te, ote = S.part(x, [2025, 2026], S.RUNS[2026])
    fy = S.RUNS[2026]
    h = te.index.tz_convert("Europe/Brussels")
    wd = h.dayofweek < 5
    recent = te.index >= "2025-12-01"
    rl = sum(te[z + "_load"] - te[z + "_wind"] - te.get(z + "_sun", 0) for z in Z[1:]) + te.GB_demand - te.GB_wind
    dm = rl.groupby(te.day.values).mean()
    dr = dm[dm.index >= "2025-12-01"]
    tight = dr.sort_values().index[-8:]
    spring = [d for d in dr.sort_values().index if d.month in (4, 5, 6)][:8]
    groups = [("Cold, still winter day (8 tightest days)", np.isin(te.day.values, tight)), ("Windy, sunny spring day (8 loosest days)", np.isin(te.day.values, spring))]
    for m in pd.period_range("2025-12", "2026-11", freq="M")[::-1]:
        groups.append((f"{m.strftime('%B %Y')}, working day", (h.tz_localize(None).to_period("M") == m) & wd & recent))
    g50 = outer_shift(x, te, fy, gas=.5)
    w50 = outer_shift(x, te, fy, wind=-.5)
    cols = [c for c in te if c != "day" and te[c].dtype.kind in "fi" and not c.startswith(("act_", "P_", "O_", "o_", "lag_", "GB_flow", "GB_INT")) and c not in ("GB_da", "FR_nuc_out", "GB_ccgt", "GB_ocgt", "GB_biomass_out", "GB_ps_out", "ttf", "fx", "coalp")]
    out, P = [], []
    for n, k in groups:
        v = te[k][cols].groupby(h[k].hour).mean()
        o = [pd.DataFrame(np.asarray(a)[k], columns=M.MARKETS).groupby(h[k].hour).mean() for a in (ote, g50, w50)]
        mid = te.index[k][len(te.index[k]) // 2].normalize()
        v.index = pd.date_range(mid, periods=24, freq="h")
        v["day"] = 0
        I = M.Inputs(v, o[0].set_axis(v.index))
        p = M.clear(I, q)[0]
        P.append(p)
        out.append(dict(name=n, season=round(float(np.cos(2 * np.pi * (mid.dayofyear - 15) / 365.25)), 4), gas=round(float(te[k].ttf.mean() / .901), 1), v={c: r(v[c]) for c in cols},
                        op={m: r(o[0][m], 1) for m in M.MARKETS}, g50={m: r(o[1][m] - o[0][m], 1) for m in M.MARKETS}, w50={m: r(o[2][m] - o[0][m], 1) for m in M.MARKETS}, check=np.round(p, 2).tolist()))
        print(n, k.sum() // 24, "days", p.mean(0).round(0))
    return out


def outer_shift(x, te, fy, **k):
    """M.outer refits on the rows of the fit years, so the changed rows are given years outside them."""
    base = x[np.isin(x.index.year, fy)]
    t = scaled(te, **k)
    t.index = t.index + pd.Timedelta(days=364 * 20)
    return M.outer(pd.concat([base, t]), fy).iloc[-len(te):].to_numpy()


CASES = [("French nuclear 10 GW lower", dict(add={"FR_nuc": -10})), ("One 1.3 GW French reactor trips", dict(add={"FR_nuc": -1.3})), ("Both Belgian reactors closed", dict(be=True)),
         ("Wind 50% lower everywhere", dict(wind=-.5)), ("Gas price 50% higher", dict(gas=.5)), ("GB cables to France, Belgium and the Netherlands closed", dict(cut=[0, 1, 2])),
         ("All German lignite closed", dict(mul={"DE_l0": 0, "DE_l1": 0, "DE_l2": 0})), ("Demand 5% higher everywhere", dict(load=1.05))]


def cases(x):
    fy = S.RUNS[2026]
    te, ote = S.part(x, [2026], fy)
    q = json.load(open(S.D / "q_2026.json"))["linked"]
    base = M.clear(M.Inputs(te, ote), q)[0]
    h = te.index.tz_convert("Europe/Brussels")
    cold, warm = np.isin(h.month, [1, 2, 3, 11]), np.isin(h.month, [5, 6, 7, 8])
    out = []
    for n, c in CASES:
        t, o = te.copy(), ote
        for k, v in c.get("add", {}).items():
            t[k] += v
        for k, v in c.get("mul", {}).items():
            t[k] *= v
        if c.get("be"):
            up = te.copy()
            up["BE_nuc"], t["BE_nuc"] = .93 * 2.056, 0.
            b = M.clear(M.Inputs(up, ote), q)[0]
        else:
            b = base
        if "wind" in c or "gas" in c:
            o = pd.DataFrame(outer_shift(x, te, fy, **{k: c[k] for k in ("wind", "gas") if k in c}), te.index, M.MARKETS)
            f = scaled(te, c.get("gas", 0.), c.get("wind", 0.))
            t = f
            if "gas" in c:
                t["GB_F"] = GBCO2 + (te.GB_F - GBCO2) * (1 + c["gas"])
        if "load" in c:
            for z in Z:
                k = "GB_demand" if z == "GB" else z + "_load"
                t[k] = t[k] * c["load"]
        ch = None
        if "cut" in c:
            def ch(d, v, P, l=c["cut"]):
                d["lk"][:, l] = 0.
        p = M.clear(M.Inputs(t, o), q, ch)[0] - b
        out.append(dict(name=n, year=p.mean(0).round(1).tolist(), winter=p[cold].mean(0).round(1).tolist(), summer=p[warm].mean(0).round(1).tolist()))
        print(n, out[-1]["winter"], out[-1]["summer"])
    return out


def results(x):
    s, c = json.load(open(S.R / "score.json")), json.load(open(S.R / "checks.json"))
    f = pd.read_parquet(S.D / "test.parquet")
    h = f.index.tz_convert("Europe/Brussels")
    m = h.strftime("%Y-%m")
    monthly = {"month": sorted(set(m))}
    for z in Z:
        g = f[[z, "cut_" + z, "real_" + z]].groupby(m).mean().round(1)
        monthly[z] = {"model": g[z].tolist(), "cut": g["cut_" + z].tolist(), "real": g["real_" + z].tolist()}
    hour = {z: {"model": f[z].groupby(h.hour).mean().round(1).tolist(), "real": f["real_" + z].groupby(h.hour).mean().round(1).tolist()} for z in Z}
    y = x.reindex(f.index)
    flows = {"month": monthly["month"]}
    for n, a, b in (("France to GB", f.f_GBFR, y.act_GBFR), ("Belgium to GB", f.f_GBBE, y.act_GBBE), ("Netherlands to GB", f.f_GBNL, y.act_GBNL),
                    ("France to Germany and Belgium", -(f.f_FRBE + f.f_FRDE), -y.act_FRCORE), ("Germany to the Netherlands", f.f_NLDE, -y.act_DENL)):
        flows[n] = {"model": a.groupby(m).mean().round(2).tolist(), "real": b.groupby(m).mean().round(2).tolist()}
    return dict(score=s, checks=c, monthly=monthly, hour=hour, flows=flows)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    x = S.load()
    q = json.load(open(S.D / "q_2026.json"))["linked"]
    st = pd.read_csv(S.ROOT / "inputs" / "stations.csv")
    on = st[~(st.year_out < 2026.9) & ~(st.year_in > 2026.9) & ~st["name"].str.startswith("Units below")]
    import build
    G = {"Natural Gas": ("g", build.GAS_EFF), "Hard Coal": ("c", build.COAL_EFF), "Lignite": ("l", build.LIG_EFF)}
    stations = []
    for z, n, fu, te, mw, yi in zip(on.zone, on["name"], on.fuel, on.tech, on.mw, on.year_in):
        if fu in G and mw >= 100:
            e = build.efficiency(fu, te, yi)
            stations.append([z, n, fu, round(mw), None if pd.isna(yi) else int(yi), round(e, 2), G[fu][0] + str(np.abs(G[fu][1] - e).argmin())])
    d = dict(zones=Z, links=M.LINKS, out=[[a, b, c, e] for a, b, c, e in M.OUT], markets=M.MARKETS, q=dict(zip(M.NAMES, np.round(q, 5).tolist())), gb_eff=M.GB_EFF.tolist(), gas_eff=build.GAS_EFF.tolist(),
             coal_eff=build.COAL_EFF.tolist(), lig_eff=build.LIG_EFF.tolist(), size=M.SIZE.tolist(), stations=stations, days=days(x, q))
    res = results(x) | {"cases": cases(x), "par": [[p[0], p[1]] for p in M.PAR]}
    json.dump(d, open(OUT / "days.json", "w"), separators=(",", ":"))
    json.dump(res, open(OUT / "results.json", "w"), separators=(",", ":"))
