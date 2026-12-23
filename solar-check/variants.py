"""Fair chances for the satellite before the idea is cut: later decisions, different forms, summer only. 2024 fits, 2025 scores."""
import json

import numpy as np
import pandas as pd

import signal_model as sm

BASE = (11, (12, 16))
GRID = [(11, (12, 16)), (11, (11, 13)), (12, (12, 14)), (12, (13, 17)), (13, (13, 15)), (13, (14, 17))]


def gain(d, extra, months=None, base=("update", "bias")):
    if months:
        d = d[d.index.month.isin(months)]
    tr, va = d.loc["2024"], d.loc["2025"]
    out = {}
    for n, c in (("without", list(base)), ("with", list(base) + extra)):
        b = sm.ols(tr[c].values, (tr.y - tr.f_da).values)
        out[n] = ((va.f_da + b[0] + va[c].values @ b[1:]).clip(lower=0) - va.y).abs()
    g = out["without"] - out["with"]
    return {"days": len(g), "mae_without": round(out["without"].mean()), "mae_with": round(out["with"].mean()),
            "gain_mw": round(g.mean(), 1), "t": round(g.mean() / g.std() * len(g) ** 0.5, 2)}


rows = []
for dec, win in GRID:
    sm.DECIDE, sm.AFTERNOON = dec, win
    d, _ = sm.days()
    scale = (d.f_da / d.fda_m.clip(lower=200)).clip(0.3, 3)
    d["scaled"] = d.surprise * scale                                      # same % surprise carried forward
    d["beyond_neso"] = d.sat_m - d.fda_m - d["update"]                    # what NESO has not already revised
    for name, extra in (("satellite", ["surprise"]), ("satellite, % carried forward", ["scaled"]), ("morning output (perfect)", ["meter"])):
        for season, months in (("all year", None), ("Apr-Sep", range(4, 10))):
            rows.append({"decision": dec, "window": f"{win[0]}-{win[1]}", "input": name, "season": season, **gain(d, extra, months)})
r = pd.DataFrame(rows)
print(r.to_string())
(sm.DATA.parent / "results").mkdir(exist_ok=True)
r.to_json(sm.DATA.parent / "results" / "variants_2025.json", orient="records", indent=1)
