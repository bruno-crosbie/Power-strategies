"""Daily run after NESO publishes tomorrow's flows and limits: forecast what is switched off in Scotland tomorrow, by half-hour, and for the five days after,
then score earlier forecasts. Writes docs/network/data/live.json.

  python live.py
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys

import lightgbm as lgb
import numpy as np
import pandas as pd

import build
import fetch
import model as M
import outlook as O
import study as S
import winds
from zones import HERE

FILE = HERE.parent / "docs" / "network" / "data" / "live.json"
PACKS = ["thermal-constraint-costs", "constraint-breakdown", "day-ahead-constraint-flows-and-limits", "historic-demand-data"]


def update():
    first = "2023-06-01"                                              # the outlook was tested with all history since then
    fetch.START = dt.date.fromisoformat(first)
    fetch.neso(PACKS)
    fetch.pull("actions")
    fetch.pull("pn")
    winds.update(first, workers=4)
    build.main()


def tomorrow(t, day):
    """Main forecast for one day, fitted on the last 12 months of known days."""
    d = pd.Index(t.index.get_level_values(0))
    y = t[[f"D{i}" for i in range(6)]].to_numpy(float)
    X = S.features(t)
    known = str((pd.Timestamp(day) - pd.Timedelta(days=S.LAG)).date())
    tr = (d >= str((pd.Timestamp(day) - pd.DateOffset(months=12)).date())) & (d < known) & t.up_gas.notna().to_numpy()
    te = d == day
    p = M.fit(t[tr], y[tr])
    f = lambda q: X[q].assign(phys=M.needs(t[q], p).max(1), n0=M.needs(t[q], p)[:, 0], n1=M.needs(t[q], p)[:, 1])
    g = lgb.LGBMRegressor(n_estimators=300, learning_rate=0.03, num_leaves=15, min_child_samples=300, subsample=0.7, subsample_freq=1, colsample_bytree=0.7, verbose=-1, seed=1)
    a, b = f(tr), f(te)
    g.fit(a, y[tr, 3] - a.phys)
    x = t[te]
    return pd.DataFrame({"sp": x.index.get_level_values(1), "off": np.clip(b.phys + g.predict(b), 0, None).round(), **{f"flow_{k}": x["flow_" + k].round() for k in M.BOUNDS},
                         **{f"lim_{k}": x["lim_" + k].where(x["lim_" + k] < 9999).round() for k in M.BOUNDS}})


def ahead(t, today):
    """MWh switched off on each of the next days, from the newest wind run."""
    D = S.daily(t)
    y = t.D3.where(t.up_gas.notna()).groupby([t.index.get_level_values(0), (t.index.get_level_values(1) - 1) // 2]).mean().dropna()
    y.index.names = ["d", "hour"]
    out = []
    for lead in O.LEADS:
        day = str((pd.Timestamp(today) + pd.Timedelta(days=lead)).date())
        x = O.frame(O.load_wind(lead), t, lead).set_index(["d", "hour"])
        x = x[~x.index.duplicated()]
        z = x.join(y.rename("y"), how="inner")
        z = z[z.index.get_level_values(0) < str((pd.Timestamp(today) - pd.Timedelta(days=1)).date())]
        n = x[x.index.get_level_values(0) == day]
        if n.empty:
            continue
        X = lambda q: q.assign(hour=q.index.get_level_values(1))
        g = lgb.LGBMRegressor(**O.TREE)
        g.fit(X(z.drop(columns="y")), z.y)
        out.append({"d": day, "lead": lead, "mwh": round(float(np.clip(g.predict(X(n)), 0, None).sum()))})
    return out


def clean(x):
    return [None if v is None or not np.isfinite(v) else float(v) for v in x]


def main():
    if "--no-update" not in sys.argv:
        update()
    now = pd.Timestamp.now(tz="Europe/London")
    today, t = str(now.date()), S.load()
    t["pn_total"] = t[[c for c in t if c.startswith("pn_") and c.endswith("wind") and int(c[3]) <= 3]].sum(axis=1)
    old = json.loads(FILE.read_text()) if FILE.exists() else {"ledger": []}
    led = {r["d"]: r for r in old["ledger"]}
    D = S.daily(t)
    known = D[D.pg.notna() & (D.index < today)]
    unit = float((known.pay + known.mwh * known.pg).tail(14).sum() / known.mwh.tail(14).sum())
    est = (known.pay + known.mwh * known.pg)
    c = known.thermal_gbp.dropna().tail(180)
    k = float(c.sum() / est.reindex(c.index).sum())
    days = sorted(set(t.index[t.flow_B6.notna()].get_level_values(0)))
    day = str((now + pd.Timedelta(days=1)).date())
    out = {"made": now.tz_convert("UTC").strftime("%Y-%m-%dT%H:%MZ"), "unit_cost": round(unit * k, 1)}
    if day in days:
        f = tomorrow(t, day)
        mwh = float(f.off.sum() / 2)
        out["tomorrow"] = {"d": day, "mwh": round(mwh), "gbp": round(mwh * unit * k), **{c: clean(f[c]) for c in f}}
        led[day] = {"d": day, "made": out["made"], "mwh": round(mwh), "gbp": round(mwh * unit * k)}                       # published before midnight, so before delivery
    elif "tomorrow" in old:
        out["tomorrow"] = old["tomorrow"]
    out["ahead"] = ahead(t, today)
    for d, r in led.items():
        if d in known.index:
            r["act_mwh"] = round(float(known.mwh[d]))
            r["wind_mwh"] = round(float(known.wind_mwh[d]))
            if np.isfinite(known.thermal_gbp[d]):
                r["act_gbp"] = round(float(known.thermal_gbp[d]))
    out["recent"] = [{"d": d, "mwh": round(r.mwh), "wind": round(r.wind_mwh), "gbp": None if not np.isfinite(r.thermal_gbp) else round(r.thermal_gbp)} for d, r in known.tail(30).iterrows()]
    out["ledger"] = [led[d] for d in sorted(led)]
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(out, separators=(",", ":")))
    print(out["made"], {k: v for k, v in out.get("tomorrow", {}).items() if k in ("d", "mwh", "gbp")}, out["ahead"])


if __name__ == "__main__":
    main()
