"""Fit, choose and score the gas balance forecast.

  python study.py choose      compare versions on October 2024 to September 2025
  python study.py score       run the chosen version on the unseen period and test every mark in RULES.md
"""
import itertools
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import model as m
from build import FIXED, LDZ

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "results"
CHOOSE, UNSEEN = ("2024-10-01", "2025-09-30"), ("2025-10-01", "2026-12-30")
PARTS = ["ndm", "dm", "gap", "power", "industry", "moffat", "fixed", "injection", "iuk_out", "lng", "storage", "continent"]
CWV_ID = dict(zip(LDZ, [f"PUBOB{i}" for i in (3726, 3727, 3728, 3729, 3730, 3731, 3734, 3732, 3733, 3735, 3736, 3737, 3738)]))


def cwv_forecast(ix, hour=16):
    """Weather index by region for day D as published by 16:00 London time on D-1."""
    v = pd.read_parquet(ROOT / "data" / "raw" / "vintages.parquet")
    v = v[v.id.isin(CWV_ID.values())]
    at = v["at"].dt.tz_convert("Europe/London").dt.tz_localize(None)
    v = v[at <= v.day - pd.Timedelta(days=1) + pd.Timedelta(hours=hour)].sort_values("at").drop_duplicates(["id", "day"], keep="last")
    w = v.pivot(index="day", columns="id", values="value").reindex(ix)
    return pd.DataFrame({z: w[i] for z, i in CWV_ID.items()})


def inputs():
    t = pd.read_parquet(ROOT / "data" / "table.parquet")
    ix = t.index
    cal, p, f, w = m.calendar(ix), m.power_inputs(ix), m.fuels(ix), cwv_forecast(ix)
    n = t[[f"ndm_{z}" for z in LDZ]].mean()
    share = (n / n.sum()).values                                                  # fixed weights, used only to form a national weather index
    nat = pd.Series(t[[f"cwv_{z}" for z in LDZ]].values @ share, ix)
    natf = pd.Series(w.values @ share, ix)
    k = lambda s, a=2: s.shift(a)                                                 # metered flows are known up to D-2
    ma = lambda s, d, a=2: s.shift(a).rolling(d, min_periods=max(2, d // 2)).mean()
    lp = np.log(t.sap)
    X, Y, Xp = {}, {}, {}
    for z in LDZ:
        c, cf = t[f"cwv_{z}"], w[z]
        base = pd.concat([cal, ma(lp, 60).rename("price60")], axis=1)
        X["ndm_" + z] = base.assign(cwv=c, cold=(3 - c).clip(lower=0), warm=(c - 12).clip(lower=0), cwx=c * cal.c1)
        Xp["ndm_" + z] = base.assign(cwv=cf, cold=(3 - cf).clip(lower=0), warm=(cf - 12).clip(lower=0), cwx=cf * cal.c1)
        Y["ndm_" + z] = t[f"ndm_{z}"]
    dev = lambda y, *n: {f"d{i}": ma(y, i) - k(y) for i in n}                                                 # recent averages against the last known value
    X["dm"] = pd.concat([cal, pd.DataFrame(dev(t.dm, 3, 7, 28))], axis=1).assign(cwv=natf - k(nat), res=p.residual - k(p.residual))
    Y["dm"] = t.dm
    Y["gap"] = t.ldz - t.ndm - t.dm
    X["gap"] = pd.DataFrame({"m7": ma(Y["gap"], 7), "m28": ma(Y["gap"], 28), "cwv": natf})
    pw = pd.DataFrame({"res": p.residual, "res2": (p.residual - 20).clip(lower=0) ** 2, "low": (12 - p.residual).clip(lower=0), "max": p.residual_max, "wind": p.wind,
                       "nuc": k(f.NUCLEAR, 1), "bio": k(f.BIOMASS, 1), "imp": ma(f.imports, 3, 1), "l": k(t.power), "m7": ma(t.power, 7), "lres": k(p.residual), "sap": k(lp)})
    X["power"], Y["power"] = pd.concat([cal, pw], axis=1), t.power
    X["industry"], Y["industry"] = pd.concat([cal[[f"wd{i}" for i in range(6)]], pd.DataFrame(dev(t.industry, 3, 7, 28))], axis=1), t.industry
    mo = t.moffat_out - t.moffat_in.fillna(0)
    X["moffat"], Y["moffat"] = pd.concat([cal, pd.DataFrame({**dev(mo, 3, 7, 28), "cwv": natf - k(nat), "wind": p.wind - k(p.wind)})], axis=1), mo
    for col in FIXED:
        y = t[col].fillna(0)
        X["fx_" + col] = pd.concat([cal[["s1", "c1", "s2", "c2"]], pd.DataFrame({**dev(y, 3, 7, 30, 90), "move": k(y) - k(y, 3), "cwv": natf - k(nat)})], axis=1)
        Y["fx_" + col] = y
    return t, X, Y, Xp, dict(cal=cal, p=p, f=f, natf=natf, nat=nat, k=k, ma=ma, lp=lp)


def run(end, settings, start="2023-06-01"):
    """All parts, then the call on flexible supply, then how it is shared."""
    t, X, Y, Xp, a = inputs()
    k, ma = a["k"], a["ma"]
    s = lambda name: dict(zip(("lam", "carry", "half_life"), settings.get(name, (10.0, 0.5, None))))
    go = lambda key, name, **kw: m.rolling(X[key], Y[key], start, end, lam=s(name)["lam"], half_life=s(name)["half_life"], carry=(s(name)["carry"], 7), **kw)
    f = pd.DataFrame(index=pd.date_range(start, end))
    f["ndm"] = sum(go("ndm_" + z, "ndm", Xp=Xp["ndm_" + z]) for z in LDZ)
    for part in ("dm", "gap", "power", "industry", "moffat"):
        f[part] = go(part, part, anchor=k(Y[part]) if part in ("dm", "industry", "moffat") else None)
    for col in FIXED:
        f[col] = go("fx_" + col, "fixed", anchor=k(Y["fx_" + col])).clip(lower=0)
    f["fixed"] = f[FIXED].sum(axis=1, min_count=6)
    f["ldz"] = f.ndm + f.dm + f.gap
    f["call"] = f.ldz + f.power + f.industry + f.moffat - f.fixed
    # sharing the call: response to its forecast against recent levels
    call_l, call_m = k(t.call), ma(t.call, 7)
    act_c = t.call
    for y, name in ((t.lng, "lng"), (t.storage, "storage"), (t.continent, "continent"), (t.injection, "injection"), (t.iuk_out + t.bbl_out, "iuk_out")):
        base = pd.DataFrame({"m7": ma(y, 7) - k(y), "m28": ma(y, 28) - k(y), "stock": k(t.storage_stock, 1), "lng": k(t.lng_stock, 1), "s1": a["cal"].s1, "c1": a["cal"].c1,
                             "we": a["cal"].wd5, "call_m": call_m - call_l})
        Xa, Xf = base.assign(call=act_c - call_l, up=(act_c - call_m).clip(lower=0)), None
        fc = f["call"].reindex(t.index)
        Xf = base.assign(call=fc - call_l, up=(fc - call_m).clip(lower=0))
        f[name] = m.rolling(Xa, y, start, end, lam=s(name)["lam"], half_life=s(name)["half_life"], carry=(s(name)["carry"], 7), Xp=Xf, anchor=k(y))
    f["injection"], f["iuk_out"] = f.injection.clip(lower=0), f.iuk_out.clip(lower=0)
    gap = f.call - f.lng - f.storage - f.continent                                       # shares must add up to the call
    sd = {c: (t[c].reindex(f.index) - f[c]).shift(2).rolling(180, min_periods=60).std() for c in ("lng", "storage", "continent")}
    tot = sum(sd.values())
    for c in sd:
        f[c] += (gap * sd[c] / tot).fillna(gap / 3)
    f["demand"] = f.ldz + f.power + f.industry + f.moffat + f.injection + f.iuk_out
    return t, f, Y, a


def actuals(t, Y):
    d = pd.DataFrame({p: Y[p] for p in ("dm", "gap", "power", "industry", "moffat")})
    for c in ("ndm", "ldz", "fixed", "call", "injection", "lng", "storage", "continent", "demand"):
        d[c] = t[c]
    d["iuk_out"] = t.iuk_out + t.bbl_out
    for c in FIXED:
        d[c] = t[c].fillna(0)
    return d


def choose():
    grid = list(itertools.product((0.1, 1.0, 3.0, 30.0, 300.0), (0.0, 0.5, 0.8), (None, 400)))
    best, tab = {}, []
    for g in grid:
        t, f, Y, _ = run(CHOOSE[1], {p: g for p in PARTS}, "2023-06-01")
        e = (actuals(t, Y).reindex(f.index) - f)[CHOOSE[0]:CHOOSE[1]].abs().mean()
        tab.append({"setting": g, **{p: round(float(e[p]), 2) for p in PARTS}})
    for p in PARTS:
        b = min(tab, key=lambda r: r[p])
        best[p] = b["setting"]
    OUT.mkdir(exist_ok=True)
    json.dump({"chosen": best, "tried": tab}, open(OUT / "choices.json", "w"), indent=1)
    print(pd.DataFrame(tab).to_string())
    print(best)


if __name__ == "__main__":
    {"choose": choose}[sys.argv[1]]() if sys.argv[1] == "choose" else __import__("score").main()
