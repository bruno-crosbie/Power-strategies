"""Follow-up checks, written after the test. Output by fuel, spikes, and the closure of the Belgian reactors in 2026.

  python checks.py
"""
import json
import warnings

import numpy as np
import pandas as pd

import model as M
import study as S

warnings.filterwarnings("ignore")


def main():
    f, x = pd.read_parquet(S.D / "test.parquet"), S.load()
    out = {}
    g = pd.read_parquet(S.D / "raw" / "de_gen_2025.parquet") / 1e3
    g = g[~g.index.duplicated()]
    a = f[f.index.year == 2025]
    out["germany_2025"] = {n: dict(model=float(a[m].mean()), real=float(g[r].mean()), corr=float(a[m].corr(g[r].reindex(a.index)))) for n, m, r in
                           (("gas", "DE_gas", "gas"), ("hard coal", "DE_coal", "coal"), ("lignite", "DE_lignite", "lignite"))}
    m = pd.read_parquet(S.D / "raw" / "de_monthly.parquet").set_index("month") / 1e3
    b = f[["DE_gas", "DE_coal", "DE_lignite"]].groupby(f.index.tz_convert("Europe/Berlin").strftime("%Y-%m")).mean()
    j = b.join(m, how="inner")
    out["germany_monthly"] = {n: dict(month=j.index.tolist(), model=j[c].round(2).tolist(), real=j[r].round(2).tolist()) for n, c, r in
                              (("gas", "DE_gas", "gas"), ("hard coal", "DE_coal", "hard_coal"), ("lignite", "DE_lignite", "lignite"))}
    r = x.GB_ccgt + x.GB_ocgt
    out["gb_gas"] = dict(model=float(f.GB_gas.mean()), real=float(r.reindex(f.index).mean()), corr=float(f.GB_gas.corr(r.reindex(f.index))))
    out["levels"] = {}
    for z in M.Z:
        p = f["real_" + z]
        c = pd.cut(p, [-1e3, 0, 50, 100, 150, 250, 1e4], labels=["below 0", "0 to 50", "50 to 100", "100 to 150", "150 to 250", "above 250"])
        out["levels"][z] = {str(k): dict(hours=int(n), real=float(p[c == k].mean()), model=float(f[z][c == k].mean())) for k, n in c.value_counts(sort=False).items()}
    # Belgian reactors: model with and without Doel 4 and Tihange 3 while both were closed, 5 April to 16 October 2026
    te, ote = S.part(x, [2026], S.RUNS[2026])
    q = json.load(open(S.D / "q_2026.json"))["linked"]
    w = (te.index >= "2026-04-05") & (te.index < "2026-10-16")
    I = M.frame(M.Inputs(te[w], ote[w]), M.clear(M.Inputs(te[w], ote[w]), q))
    t2 = te[w].copy()
    t2["BE_nuc"] += .93 * 2.056
    J = M.frame(M.Inputs(t2, ote[w]), M.clear(M.Inputs(t2, ote[w]), q))
    out["belgium_2026"] = {z: float((I[z] - J[z]).mean()) for z in M.Z} | {"imports": float((J.f_FRBE - I.f_FRBE + I.f_BEDE - J.f_BEDE + I.f_BENL - J.f_BENL - I.f_GBBE + J.f_GBBE).mean())}
    json.dump(out, open(S.R / "checks.json", "w"), indent=1)
    print(json.dumps({k: v for k, v in out.items() if k != "germany_monthly"}, indent=None))


main()
