"""Collects the stored results into docs/strategy-adaptation/data/study.json. No raw prices except four example days.
Run after update.py, losses.py, overfit.py and score_overfit.py."""
import json
import numpy as np
from update import D, ROOT, y, idx
r = lambda n: json.load(open(ROOT / f"results/{n}.json"))
src, of = r("sources"), r("overfit")
ridge = next(q for q in src["rules"] if q["name"].startswith("Ridge")); gap = {m["year"]: m["abs_spread"] for m in src["year_market"]}
income = [dict(year=q["year"], pnl=q["pnl"], per_mwh=q["per_mwh"], mwh=round(q["pnl"] / q["per_mwh"]), spread=gap[q["year"]]) for q in ridge["years"]]
LAMS = (0.0, 0.01, 0.1)
M = [m for m in of["models"] if m["seed"] == 0 and m["T"] in (30, 90) and m["lam"] in LAMS]
M.sort(key=lambda m: (m["T"], m["lam"], m["P"] if m["P"] > 0 else 1e12))
d0 = idx("2025-06-10"); a, e = D.row0[d0], D.row0[d0 + 4]; pred = {}
for T in (30, 90):
    Z = np.load(ROOT / f"data/pred_T{T}_s0.npz")
    for (P, lam), p in zip(Z["keys"], Z["pred"]):
        if lam in LAMS: pred[f"{T}_{lam:g}_{int(P)}"] = [round(float(v), 1) for v in np.nan_to_num(p[a:e])]
for m in M: m["lam"] = float(m["lam"])
out = dict(income=income, ageing=r("ageing"), ways=r("ways"), ways_price=r("ways_price"), grid=r("update_grid"), losses=r("losses"), overfit=M, ridge=of["ridge"], tests=of["tests"], price=[m for m in of["price"]["models"] if m["lam"] in (0.0, 0.001)], price_linear=of["price"]["linear"],
           sample=dict(days=[f"{t.day} {t:%b %Y}" for t in D.days[d0:d0 + 4]], actual=[round(float(v), 1) for v in np.nan_to_num(y[a:e])], pred=pred))
p = ROOT.parent / "docs/strategy-adaptation/data/study.json"; p.write_text(json.dumps(out).replace("NaN", "null")); print(p.stat().st_size)
