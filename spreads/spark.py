"""Spark spread rules G (US next-day power) and H (GB gas cost anchor), and the value of a GB gas plant.
Usage: python spark.py train | test | plant.  DATA_DIR holds the inputs listed in README.md.
"""
import glob
import json
import os
import sys

import numpy as np
import pandas as pd

from common import score, tstat

D = os.environ.get("DATA_DIR") or os.environ["EIA_DIR"]
G_TRAIN, G_TEST = ("2020-11-01", "2025-06-23"), ("2025-06-24", "2026-12-19")
H_TRAIN, H_TEST = ("2022-01-01", "2024-12-31"), ("2025-01-01", "2026-12-31")
HUBS = {"PJM WH Real Time Peak": ("PJM", 7, 23), "Nepool MH DA LMP Peak": ("ISONE", 7, 23),
        "SP15 EZ Gen DA LMP Peak": ("CAISO", 6, 22)}
EFF, KG = 0.491, 0.184                                  # efficiency and t CO2/MWh of gas, both on gross heat value
UKA = {2022: 83.03, 2023: 64.90, 2024: 41.84, 2025: 49.41, 2026: 59.69}  # gov.uk yearly averages (12 months to 11 Nov)
CPS = 18.0
G_COST, H_COST = 0.50, 1.00


# ---------- G ----------
def settlements():
    pjm = pd.concat([pd.read_csv(f, skiprows=3, usecols=["Local Date", "Hour Number", "Western Hub LMP"])
                     for f in sorted(glob.glob(f"{D}/lmp/pjm_lmp_rt_hr_hubs_*.csv"))])
    pjm.columns = ["date", "h", "p"]
    pjm["h"] -= 1
    pjm["m"] = "PJM"
    da = pd.read_parquet(f"{D}/us_da.parquet")
    da = da[((da.m == "ISONE") | ((da.m == "CAISO") & (da.hub == "SP-15 LMP")))][["m", "date", "h", "da"]]
    x = pd.concat([pjm, da.rename(columns={"da": "p"})])
    x["date"] = pd.to_datetime(x.date)
    out = {}
    for m, a, b in HUBS.values():
        y = x[(x.m == m) & (x.h >= a) & (x.h < b)].groupby("date").p.agg(["mean", "size"])
        out[m] = y["mean"][y["size"] >= 15]
    return out


def ice_table():
    d = pd.read_pickle(f"{D}/ice_e.pkl")
    d.columns = ["hub", "trade", "start", "end", "hi", "lo", "p", "chg", "vol", "n", "cp"]
    d["hub"] = d.hub.str.strip()
    for c in ("trade", "start", "end"):
        d[c] = pd.to_datetime(d[c], errors="coerce")
    d = d[d.hub.isin(HUBS)].dropna(subset=["trade", "start", "end"]).sort_values("trade")
    gas = pd.read_excel(f"{D}/RNGWHHDd.xls", sheet_name=1, skiprows=2).iloc[:, :2].dropna()
    gas.columns = ["trade", "gas"]
    gas["trade"] = pd.to_datetime(gas.trade) + pd.Timedelta(days=1)  # previous day's gas price at the latest
    d = pd.merge_asof(d, gas.sort_values("trade"), on="trade")
    st = settlements()
    rows = []
    for hub, g in d.groupby("hub"):
        s = st[HUBS[hub][0]]
        g = g.copy()
        hr = g.p / g.gas
        g["rel"] = hr / hr.shift(1).rolling(60, min_periods=40).median() - 1
        peak = [[x for x in pd.date_range(a, b) if x.dayofweek < 6 or a == b] for a, b in zip(g.start, g.end)]
        g["settle"] = [s.reindex(x).mean() if s.reindex(x).notna().all() else np.nan for x in peak]
        rows.append(g)
    return pd.concat(rows).dropna(subset=["rel", "settle"])


def g_versions():
    return {f"{int(t*100)}% {side}": (t, side) for t in (0, .10, .25) for side in ("sell only", "two-way")}


def g_pnl(d, ver, span):
    t, side = g_versions()[ver]
    q = -(d.rel > t).astype(float) + (0 if side == "sell only" else (d.rel < -t).astype(float))
    d = d.assign(g=q * (d.settle - d.p), c=q.abs() * G_COST, n=q.abs())
    d = d[(d.trade >= span[0]) & (d.trade <= span[1])]
    x = d.groupby("trade")[["g", "c", "n"]].sum()
    return x.g, x.c, x.n.sum(), d


# ---------- H ----------
def gas_cost(days):
    """Gas plant fuel and carbon cost, GBP/MWh of power, using the gas price two days before delivery."""
    g = pd.read_parquet(f"{D}/gas_daily.parquet").sap.dropna()
    g.index = pd.to_datetime(g.index) + pd.Timedelta(days=2)
    fuel = g.reindex(pd.date_range(g.index[0], g.index[-1])).ffill(limit=3).reindex(days) * 10  # p/kWh -> GBP/MWh
    carbon = pd.Series([UKA[d.year] + CPS for d in days], days) * KG
    return (fuel + carbon) / EFF


def gb():
    p = pd.read_csv(f"{D}/neso_da.csv")
    p["t"] = pd.to_datetime(p.Date + " " + p["Delivery Period"].str[:5], utc=True)
    p = p.drop_duplicates("t").set_index("t").Price.rename("da")
    m = pd.read_parquet(f"{D}/gb_mid.parquet").set_index("t").mid.resample("1h").agg(["mean", "count"])
    x = pd.concat([p, m["mean"][m["count"] == 2].rename("mid")], axis=1, sort=True).dropna()
    x = x["2021-12-31 23:00":"2026-12-31"]
    x["day"] = (x.index + pd.Timedelta(hours=1)).tz_localize(None).normalize()  # auction day is the CET day, in winter time
    x = x[(x.day >= "2022-01-03") & (x.day.dt.year <= 2026)]
    cost = gas_cost(pd.DatetimeIndex(sorted(x.day.unique())))
    x["cost"] = x.day.map(cost)
    x = x.dropna()
    x["css"] = x.da - x.cost
    w = x.pivot_table(index="day", columns=x.index.hour, values="css")
    base = w.shift(1).rolling(30, min_periods=20).mean().stack()
    x["rel"] = x.css - pd.Series([base.get((d, h), np.nan) for d, h in zip(x.day, x.index.hour)], x.index)
    return x


def h_versions():
    return {f"GBP{t} {side}": (t, side) for t in (10, 20, 40) for side in ("two-way", "buy only")}


def h_pnl(x, ver, span):
    t, side = h_versions()[ver]
    q = (x.rel < -t).astype(float) - (0 if side == "buy only" else (x.rel > t).astype(float))
    y = pd.DataFrame({"g": q * (x.mid - x.da), "c": q.abs() * H_COST, "n": q.abs(), "day": x.day})
    y = y[(y.day >= span[0]) & (y.day <= span[1])].groupby("day").sum()
    return y.g, y.c, y.n.sum()


# ---------- plant ----------
def plant(x, start_cost=40.0, var=2.0, extra_cost=0.0):
    """1 MW gas plant. Commits each day to its best single run of 4 hours or more on day-ahead prices (perfectly
    known auction prices), then may buy back hours whose intraday price is below its running cost."""
    rows = []
    for day, g in x.groupby("day"):
        if len(g) < 23:
            continue
        run_cost = g.cost.values + var + extra_cost
        s = np.concatenate([[0], np.cumsum(g.da.values - run_cost)])
        best, a, b = 0.0, 0, 0
        for i in range(len(s)):
            for j in range(i + 4, len(s)):
                if s[j] - s[i] - start_cost > best:
                    best, a, b = s[j] - s[i] - start_cost, i, j
        flex = np.maximum(run_cost[a:b] - g.mid.values[a:b] - H_COST, 0).sum() if b else 0.0
        rows.append((day, best, flex, b - a, g.css.mean()))
    return pd.DataFrame(rows, columns=["day", "day_ahead", "buy_back", "hours", "css"]).set_index("day")


def main(mode):
    path = "results/frozen.json"
    book = json.load(open(path))
    if mode == "plant":
        x, out = gb(), {}
        for nm, e in (("base", 0), ("carbon +20", 20 * KG / EFF), ("carbon -20", -20 * KG / EFF)):
            p = plant(x, extra_cost=e)
            y = p.groupby(p.index.year)
            out[nm] = {int(k): dict(days=len(v), day_ahead_gbp_per_kw=round(v.day_ahead.sum() / 1000, 1),
                                    buy_back_gbp_per_kw=round(v.buy_back.sum() / 1000, 1),
                                    hours=int(v.hours.sum()), mean_clean_spark=round(v.css.mean(), 1),
                                    share_from_best_10pct_days=round(v.day_ahead.nlargest(len(v) // 10).sum() / v.day_ahead.sum(), 2))
                       for k, v in y}
            print(nm, *out[nm].items(), sep="\n  ")
        json.dump(out, open("results/gas_plant_value.json", "w"), indent=1)
        return
    d, x = ice_table(), gb()
    if mode == "train":
        for r, vs, f in (("G", g_versions(), lambda v: g_pnl(d, v, G_TRAIN)), ("H", h_versions(), lambda v: h_pnl(x, v, H_TRAIN))):
            t, info = {}, {}
            for v in vs:
                g, c, n = f(v)[:3]
                t[v] = round(tstat(g - c), 3)
                info[v] = (int(n), round((g - c).sum() / n, 2))
            best = max(t, key=t.get)
            book[r] = dict(version=best, train_t=t[best], all_versions=t)
            print(r, best, t, info)
        json.dump(book, open(path, "w"), indent=1)
        return
    out = {}
    for r, res in (("G", g_pnl(d, book["G"]["version"], G_TEST)), ("H", h_pnl(x, book["H"]["version"], H_TEST))):
        g, c, n = res[:3]
        out[r] = score(g, c, book[r]["train_t"]) | dict(version=book[r]["version"], train_t=book[r]["train_t"],
                                                        contracts_or_mwh=int(n), net_per_mwh=round(float((g - c).sum() / n), 2))
        print(r, out[r])
        if r == "G":
            q = res[3][res[3].n > 0]
            out[r]["by_hub_per_mwh"] = ((q.g - q.c).groupby(q.hub).mean().round(2)).to_dict()
            print(out[r]["by_hub_per_mwh"])
    json.dump(out, open("results/spark_unseen.json", "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
