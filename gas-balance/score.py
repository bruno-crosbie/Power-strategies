"""Score the chosen model on the unseen period and test every mark in RULES.md.    python study.py score"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

import model as m
import study as st
from build import FIXED

ROOT = Path(__file__).resolve().parent
CONT_MAX = 83 * 11.0                              # GWh a day through both continental pipelines, Winter Outlook 2025
LNG_MAX = 150 * 11.0                              # GWh a day, assessed winter LNG capability, Winter Outlook 2025


def capability(t):
    """What the flexible sources could deliver on the day: LNG limited by tank stock, storage by reported deliverability and stock, continental pipelines by size."""
    lng = np.minimum(LNG_MAX, (t.lng_stock - 1000).clip(lower=0) / 2)
    sto = np.minimum(t.storage_deliverability, t.storage_stock)
    return lng + sto + CONT_MAX


def mae(e):
    return float(e.abs().mean())


def main():
    ch = json.load(open(ROOT / "results" / "choices.json"))["chosen"]
    t, f, Y, a = st.run(st.UNSEEN[1], ch)
    A = st.actuals(t, Y).reindex(f.index)
    f.to_parquet(ROOT / "data" / "forecast.parquet")
    A.to_parquet(ROOT / "data" / "actual.parquet")
    U = slice(*st.UNSEEN)
    t0 = t.reindex(f.index)
    R = {"period": st.UNSEEN}
    last = A.shift(2)

    # 1 balance
    R["balance"] = {"unexplained_pct": 100 * mae(t0.unexplained[U]) / float(t0.demand[U].mean()), "mean_gwh": float(t0.unexplained[U].mean())}
    # 2 demand against National Gas
    ng = t0.ng_forecast_mcm * t0.cv.shift(2)
    d = pd.DataFrame({"y": A.demand, "own": f.demand, "ng": ng, "last": last.demand}).assign(avg=lambda x: (x.own + x.ng) / 2)[U].dropna()
    e = d.sub(d.y, axis=0)
    gain = e.ng.abs() - e.avg.abs()
    b, tv = m.nw_t(np.ones((len(gain), 1)), gain)
    b2, tv2 = m.nw_t(np.ones((len(gain), 1)), e.ng.abs() - e.own.abs())
    R["demand"] = {"n": len(d), "own": mae(e.own), "national_gas": mae(e.ng), "average": mae(e.avg), "last": mae(e["last"]), "bias_own": float(e.own.mean()), "bias_ng": float(e.ng.mean()),
                   "t_own": float(tv2[0]), "t_average": float(tv[0]), "mean": float(d.y.mean())}
    cold = d.y >= d.y.quantile(.9)
    R["demand"]["top10"] = {k: mae(e[k][cold]) for k in ("own", "ng", "avg")}
    # each part
    R["parts"] = {}
    for p in ["ndm", "dm", "power", "industry", "moffat", "iuk_out", "injection", "fixed", *FIXED, "lng", "storage", "continent", "call"]:
        x = pd.DataFrame({"y": A[p], "f": f[p], "l": last[p], "w": A[p].shift(7)})[U].dropna()
        R["parts"][p] = {"n": len(x), "mean": float(x.y.mean()), "model": mae(x.f - x.y), "last": mae(x.l - x.y), "week": mae(x.w - x.y)}
    # 3, 4
    R["fixed_gain_pct"] = 100 * (1 - R["parts"]["fixed"]["model"] / R["parts"]["fixed"]["last"])
    R["flex_gain_pct"] = 100 * (1 - R["parts"]["call"]["model"] / R["parts"]["call"]["last"])
    # 5 range from the last 365 known errors
    err = A.call - f.call
    q = {k: err.shift(2).rolling(365, min_periods=120).quantile(v) for k, v in (("lo", .1), ("hi", .9))}
    lo, hi = f.call + q["lo"], f.call + q["hi"]
    ok = lo.notna() & A.call.notna()
    ins = ((A.call >= lo) & (A.call <= hi))[ok][U]
    R["range"] = {"inside_pct": 100 * float(ins.mean()), "width": float((hi - lo)[U].mean())}
    pd.DataFrame({"lo": lo, "hi": hi}).to_parquet(ROOT / "data" / "range.parquet")
    # 6, 7 price
    dl = 100 * np.log(t0.sap).diff()
    sur = err / 100
    chg = (f.call - A.call.shift(2)) / 100

    def reg(y, X, span):
        z = pd.concat([y.rename("y"), X], axis=1)[span].replace([np.inf, -np.inf], np.nan).dropna()
        b, tv = m.nw_t(np.column_stack([np.ones(len(z)), z.iloc[:, 1:]]), z.y)
        return {"n": len(z), **{c: [float(b[i + 1]), float(tv[i + 1])] for i, c in enumerate(z.columns[1:])}}
    pre = slice("2023-10-01", "2025-09-30")
    for nm, span in (("unseen", U), ("before", pre)):
        R.setdefault("price_surprise", {})[nm] = reg(dl, sur.rename("surprise"), span)
        R.setdefault("price_forecast", {})[nm] = reg(dl, chg.rename("change"), span)
    parts = pd.DataFrame({"ldz": (A.ldz - f.ldz), "power": A.power - f.power, "supply": -(A.fixed - f.fixed)}) / 100
    R["price_surprise"]["by_source"] = reg(dl, parts, U)
    # 8 power
    cap = capability(t0)
    tight = (A.call / cap).rename("tight")
    R["tight"] = {"mean": float(tight[U].mean()), "max": float(tight[U].max()), "max_day": str(tight[U].idxmax().date())}
    pw = power_price().reindex(f.index)
    p = a["p"].reindex(f.index)
    fu = a["f"].reindex(f.index)
    dem_gw = fu[[c for c in fu if c not in ("imports", "PS") and not c.startswith("INT")]].sum(axis=1) + fu.imports
    X = pd.DataFrame({"gas": t0.sap / .49, "wind": fu.WIND, "demand": dem_gw, "peak": (dem_gw - fu.WIND - 20).clip(lower=0), "year": np.arange(len(f)) / 365, "tight": 10 * tight})
    R["power_price"] = {"unseen": reg(pw, X, U), "before": reg(pw, X, pre)}
    X2 = X.drop(columns="tight").assign(short=10 * (tight - .5).clip(lower=0))
    R["power_price"]["tight_only"] = {**reg(pw, X2, U), "days": int((tight[U] > .5).sum())}
    R["power_price"]["tight_only_before"] = {**reg(pw, X2, pre), "days": int((tight[pre] > .5).sum())}
    pd.DataFrame({"tight": tight, "cap": cap, "power": pw, "ccgt": fu.CCGT}).to_parquet(ROOT / "data" / "tight.parquet")
    R["marks"] = [
        ["Balance", R["balance"]["unexplained_pct"] < 2], ["Demand", R["demand"]["own"] < R["demand"]["national_gas"]], ["Demand, both averaged", R["demand"]["t_average"] > 2 and R["demand"]["average"] < R["demand"]["national_gas"]],
        ["Inflexible supply", R["fixed_gain_pct"] >= 3], ["Flexible supply", R["flex_gain_pct"] >= 10], ["Range", 75 <= R["range"]["inside_pct"] <= 85],
        ["Gas price", R["price_surprise"]["unseen"]["surprise"][1] > 2], ["Trade test", abs(R["price_forecast"]["unseen"]["change"][1]) > 3.2], ["Power price", R["power_price"]["unseen"]["tight"][1] > 2]]
    R["marks"] = [[a, bool(b)] for a, b in R["marks"]]
    json.dump(R, open(ROOT / "results" / "score.json", "w"), indent=1)
    print(json.dumps(R, indent=1))


def power_price():
    """Average half-hourly market index (Elexon MID) per gas day."""
    x = pd.read_parquet(ROOT / "data" / "raw" / "mid.parquet")
    return m.gas_day_mean(x.set_index("t").v)
