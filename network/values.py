"""What each boundary is worth, what the new sea cables would save, and how a year with NESO's planned limits would look.

The network model is fitted on the whole year in question (a description, not a forecast). A change to the network changes the need at each boundary it
crosses. Results are given as a share of the model's own total and applied to the actual MWh and NESO's published cost.

  python values.py
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

import model as M
import study as S
from fetch import DATA, neso_csv
from zones import HERE

CROSS = {"Eastern Green Link 1 (Torness to Durham, 2 GW)": [0, 0, 0, 1, 1, 0], "Eastern Green Link 2 (Peterhead to Drax, 2 GW)": [1, 1, 1, 1, 1, 1],
         "Both links": [1, 1, 1, 2, 2, 1]}


def year(t, y):
    x = t[t.index.get_level_values(0).str[:4] == str(y)]
    x = x[x.up_gas.notna() & x.flow_B6.notna()]
    Y = x[[f"D{i}" for i in range(6)]].to_numpy(float)
    best = min((M.fit(x, Y, s) for s in (None, np.r_[1.0, .4, .9, .3, .3, .3, np.log([400, 500, 500, 800])])), key=lambda p: p["loss"])
    return x, best


def cost_per_mwh(x):
    g = x.groupby(level=0)
    d = pd.DataFrame({"mwh": g.D3.sum() / 2, "pay": g.pay.sum(), "pg": g.upg_gas.sum() / g.up_gas.sum()})
    d = d.join(pd.read_parquet(DATA / "days.parquet").thermal_gbp)
    est = d.pay + d.mwh * d.pg
    ok = d.thermal_gbp.notna() & est.notna()
    k = d.thermal_gbp[ok].sum() / est[ok].sum()
    return (d.pay.rolling(7, min_periods=1, center=True).sum() / d.mwh.rolling(7, min_periods=1, center=True).sum() + d.pg) * k, d


def main():
    t, out = S.load(), {}
    for y in (2024, 2025, 2026):
        x, p = year(t, y)
        c, d = cost_per_mwh(x)
        ch = c.reindex(x.index.get_level_values(0)).to_numpy()
        base = M.needs(x, p)
        tot = base.max(1)
        v0, g0 = tot.sum() / 2, np.nansum(tot * ch) / 2
        ratio, mwh, gbp = d.mwh.sum() / v0, d.mwh.sum(), d.thermal_gbp.sum()

        def change(add):
            z = x.copy()
            for i, b in enumerate(M.BOUNDS):
                z["lim_" + b] = z["lim_" + b] + add[i]
            n = M.needs(z, p).max(1)
            return 1 - n.sum() / 2 / v0, 1 - np.nansum(n * ch) / 2 / g0

        r = {"mwh": mwh, "gbp": gbp, "model_ratio": ratio, "slope": p["slope"], "margin": p["margin"], "sigma": p["sigma"], "days": len(d),
             "binding": {b: float((base[:, i] >= tot - 1e-9)[tot > 100].mean()) for i, b in enumerate(M.BOUNDS)},
             "above": {b: float((x["flow_" + b] > x["lim_" + b]).mean()) for b in M.BOUNDS}, "limit": {b: float(x["lim_" + b].where(x["lim_" + b] < 9999).mean()) for b in M.BOUNDS}}
        r["plus100"] = {b: dict(zip(("mwh", "gbp"), (float(a * k) for a, k in zip(change([100 * (i == j) for j in range(6)]), (mwh, gbp))))) for i, b in enumerate(M.BOUNDS)}
        r["plus100"]["B4 and B5"] = dict(zip(("mwh", "gbp"), (float(a * k) for a, k in zip(change([0, 100, 100, 0, 0, 0]), (mwh, gbp)))))
        # does the actual amount respond to the limit as it should? straight-line fit where B4 or B5 is the tightest and flow is above the limit
        q = (base[:, 1:3].max(1) >= tot - 1e-9) & (x.flow_B4 > x.lim_B4).to_numpy()
        A = np.c_[x.flow_B4[q], x.lim_B4[q], np.ones(q.sum())]
        r["response"] = {"n": int(q.sum()), "flow": float(np.linalg.lstsq(A, x.D3[q], rcond=None)[0][0]), "limit": float(np.linalg.lstsq(A, x.D3[q], rcond=None)[0][1])}
        r["plus100"]["all"] = dict(zip(("mwh", "gbp"), (float(a * k) for a, k in zip(change([100] * 6), (mwh, gbp)))))
        r["links"] = {k: dict(zip(("mwh", "gbp"), map(float, change(2000 * np.array(v))))) for k, v in CROSS.items()}
        out[y] = r
        print(y, json.dumps({k: v for k, v in r.items() if k not in ("margin", "sigma")}, default=float))
    # planned limits, weather and flows of 2025 and 2026
    lim = neso_csv("24-months-ahead-constraint-limits").dropna(subset=["YEAR"])
    lim.columns = [c.strip() for c in lim.columns]
    x25, _ = year(t, 2025)
    x26, p = year(t, 2026)
    c26, _ = cost_per_mwh(x26)
    fut = {}
    for w, x in (("2025", x25), ("2026", x26)):
        d = pd.to_datetime(x.index.get_level_values(0))
        for y in (2027, 2028):
            L = lim[lim.YEAR == y].set_index("Week No")
            wk = np.clip(((d.dayofyear - 1) // 7 + 1), L.index.min(), L.index.max())
            z = x.copy()
            for b, c in {"B2": "SSEN_S", "B4": "SSE_SP2", "B6": "SCOTEX", "B7": "HARSPNBLY", "B7a": "SSHARN3"}.items():
                z["lim_" + b] = L[c].reindex(wk).to_numpy(float)
            z["lim_B5"] = np.minimum(L["NKILGRMO"].reindex(wk).to_numpy(float), 9998)
            n = pd.Series(M.needs(z, p).max(1) / 2, index=d).groupby(d.month).sum() * out[2026]["model_ratio"]
            fut[f"{y}_{w}"] = n.round(0).tolist()
    f = neso_csv("24-months-ahead-constraint-cost-forecast")
    f.columns = ["model", "month", "gbp", "mwh"]
    out["future"] = fut
    out["neso_forecast"] = f.to_dict("records")
    print({k: round(sum(v) / 1e6, 1) for k, v in fut.items()})
    json.dump(out, open(HERE / "results" / "values.json", "w"), indent=1, default=float)


if __name__ == "__main__":
    main()
