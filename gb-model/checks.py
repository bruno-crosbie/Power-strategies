"""Three follow-up checks on the test period: response to a wind surprise, a simpler trading signal, and where the trading result came from."""
import json
import warnings

import numpy as np
import pandas as pd

import build
import study
from study import RES, RUN, t_stat, trade, within

warnings.filterwarnings("ignore")
Y = [2025, 2026]
p = pd.read_parquet(RUN / "scored_2025-2026.parquet")
x = pd.read_parquet(RUN / "inputs_auction.parquet").reindex(p.index)
o = build.outturn()[["wind", "demand", "mid", "da"]].resample("h").mean().reindex(p.index)
out = {}

# 1. Residual demand came out higher or lower than forecast at 09:00 the day before. The auction could not know. How far did the later index move, and how far did the stack say?
q = pd.read_csv(RES / "parameters.csv", index_col=0)
f0 = pd.read_parquet(RUN / "inputs_auction.parquet")
parts = []
for s, r in q.iterrows():
    a = pd.Timestamp(s, tz="UTC")
    if a.year < 2025:
        continue
    f = build.with_units(f0, pd.read_parquet(RUN / f"units_{a:%Y%m%d}.parquet"))
    f = f[(f.index >= a) & (f.index < min(a + pd.DateOffset(months=3), study.END))]
    g = f.copy()
    g["wind"], g["demand"] = o.wind.reindex(f.index).fillna(f.wind), o.demand.reindex(f.index).fillna(f.demand)
    parts.append(study.model.clear(g, r.values).price - study.model.clear(f, r.values).price)
d = pd.DataFrame({"model": pd.concat(parts), "real": o["mid"] - o.da, "err": ((o.demand - o.wind) - (x.demand - x.wind)) / 1e3, "day": x.day}).dropna()
d["bin"] = pd.cut(d.err, [-99, -3, -2, -1, 1, 2, 3, 99], labels=["3+ GW lower", "2 to 3 lower", "1 to 2 lower", "within 1", "1 to 2 higher", "2 to 3 higher", "3+ GW higher"])
out["surprise"] = [{"bin": k, "hours": len(g), "gw": round(g.err.mean(), 2), "model": round(g.model.mean(), 2), "real": round(g.real.mean(), 2), "real_median": round(g.real.median(), 2)} for k, g in d.groupby("bin", observed=True)]
c = np.polyfit(d.model.clip(-60, 60), d.real.clip(-60, 60), 1)
out["surprise_fit"] = {"slope": round(c[0], 2), "corr": round(d.model.clip(-60, 60).corr(d.real.clip(-60, 60)), 3)}

# 2. The same trade from forecasts that know nothing about the stack
z = pd.read_parquet(RUN / "inputs_auction.parquet").reindex(p.index)
z["da"], z["mid"] = p.da, p.mid
out["other_signals"] = {n: {k: v for k, v in trade(p[f"f_{n}"], z, 10, more=False).items() if k != "by_year"} for n in ("naive", "linear_lags", "trees", "trees_stack", "stackL")}
gap = p.f_stackL - p.da
pos = np.sign(gap).where(gap.abs() > 10, 0.)
v = (pos * (p.mid - p.da) - pos.abs()).fillna(0)
out["always_sell"] = round(float((p.da - p.mid - 1).mean()), 2)
out["monthly"] = {str(k): round(float(g)) for k, g in v.groupby(z.day.dt.to_period("M")).sum().items()}
dd = v.groupby(z.day).sum()
out["best_days"] = {str(k.date()): round(float(g)) for k, g in dd.nlargest(5).items()}
v.groupby(z.day).sum().to_frame("pnl").to_parquet(RUN / "trade_daily.parquet")
(RES / "checks.json").write_text(json.dumps(out, indent=1, default=float))
print(json.dumps(out, indent=1, default=float))

# 4. Who fills a change in wind? Hour-to-hour changes: change of gas, cables, storage per GW of change in demand minus wind, real against stack
e = study.runs("explain")
h = build.outturn().reindex(e.index)
e, h = e[e.index >= "2025-01-01"], h[h.index >= "2025-01-01"]
for lag, name in ((2, "one hour"), (48, "one day")):
    dx = ((h.demand - h.wind) / 1e3).diff(lag)
    pn = pd.concat([dx] + [build.half_hourly(pd.read_parquet(RUN / "units_20261001.parquet"))[f"p_{m}"].reindex(e.index).diff(lag) for m in ("FR", "NL", "NO_1", "IE_SEM")], axis=1)
    A = np.column_stack([np.ones(len(pn)), pn])
    res = {}
    for k, real, mod in (("gas", (h.ccgt + h.ocgt) / 1e3, e.gas), ("imports", h.imports / 1e3, e.imports), ("storage", (h.ps_out + h.other_out) / 1e3, e.storage), ("biomass", h.biomass_out / 1e3, e.biomass)):
        row = []
        for y in (real.diff(lag), mod.diff(lag)):
            ok = np.isfinite(A).all(1) & y.notna().values
            row.append(round(float(np.linalg.lstsq(A[ok], y[ok], rcond=None)[0][1]), 2))
        res[k] = {"real": row[0], "stack": row[1]}
    out.setdefault("fill", {})[name] = res
(RES / "checks.json").write_text(json.dumps(out, indent=1, default=float))
print(json.dumps(out["fill"], indent=1))
