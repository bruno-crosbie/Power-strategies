"""Writes the data files of the web page (docs/battery/data) from the backtest, the fleet reconstruction and the forecasts.

  summary.json     results by period, month and policy; locations; durations; real fleet; forecast scores; capacity market
  zones.json       27 network charging zones: outline, charges, loss factor, region
  sites.json       battery units on the map
  days.json        inputs of every 2026 delivery day for the in-browser optimiser
  accept/<n>.json  balancing acceptances per region for the same days

python export.py          everything (needs data/runs.pkl and data/fleet)
python export.py days     only days.json, from the price tables
"""
import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import core as C
from backtest import SPLIT, Battery, Policy, day_plan, inputs
from fetch import DATA, load
from results_run import REGIONS

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "docs" / "battery" / "data"
RES = HERE / "results"
STREAMS = ["da", "id", "bm", "response", "reserve"]
FIRST = "2026-01-01"

# Capacity market. Clearing price £/kW/yr and battery de-rating factor by duration, NESO Data Portal (de-rating) and
# NESO final auction reports (clearing). 1 h, 2 h, 4 h.
CM = [{"year": "2025/26", "auction": "T-4", "price": 30.59, "derate": [.1996, .3973, .6486]},
      {"year": "2025/26", "auction": "T-1", "price": 20.00, "derate": [None, .2715, None]},
      {"year": "2026/27", "auction": "T-4", "price": 63.00, "derate": [.1181, .2363, .4586]},
      {"year": "2026/27", "auction": "T-1", "price": 5.00, "derate": [.1361, .2722, .5444]},
      {"year": "2027/28", "auction": "T-4", "price": 65.00, "derate": [.0774, .1539, .3078]},
      {"year": "2028/29", "auction": "T-4", "price": 60.00, "derate": [.1047, .2094, .4174]},
      {"year": "2029/30", "auction": "T-4", "price": 27.10, "derate": [.1099, .2198, .4396]}]
# Published index of the real fleet, £k/MW/yr including about 6 to 8 of capacity market (Modo Energy monthly articles)
INDEX = {"2025-09": 71, "2025-11": 59, "2025-12": 47.5, "2026-01": 52, "2026-08": 57, "2026-09": 99, "2026-10": 93}


def dump(name, obj):
    f = OUT / f"{name}.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(obj, separators=(",", ":"), allow_nan=False))
    print(f"  {name:<14} {f.stat().st_size / 1e3:>8,.0f} kB")


def r(x, n=2):
    """Rounded nested list with None for gaps."""
    a = np.asarray(x, float)
    if a.ndim > 1:
        return [r(v, n) for v in a]
    return [None if not np.isfinite(v) else int(v) if v == int(v) else round(float(v), n) for v in a]


def ann(df, P=1.0):
    k = 365 / P
    d = {s: round(float(df[s].mean() * k)) for s in STREAMS + ["total"]}
    return d | {"cycles": round(float(df.cycles.mean()), 2), "short": round(float(df.short.mean()), 2), "days": len(df)}


def periods(df):
    return {k: ann(df.loc[a:z]) for k, (a, z) in SPLIT.items()}


# ---------------------------------------------------------------- browser days
def days_file():
    days, daily, cube, carry, _ = inputs()
    b, p = Battery(), Policy()
    s, sp, out = 0.0, (0.0, 0.0), []
    def an(D, stage, col):
        c = cube[stage, col]
        a = c.loc[D].values.reshape(6, 12) if D in c.index else np.zeros((6, 12))
        return r(np.nan_to_num(a.astype(float)))
    for D in [d for d in days if d >= pd.Timestamp(FIRST) - pd.Timedelta(days=3)]:
        g = days[D]
        if g.mid.isna().any():                                  # not fully settled yet
            continue
        x = day_plan(D, b, p, s, *sp)
        if D >= pd.Timestamp(FIRST):
            out.append({"d": f"{D:%Y-%m-%d}", "t0": int(g.t.iloc[0].timestamp()), "blk": "".join(map(str, g.blk)), "s0": r([s, *sp], 4),
                        "da": r(g.da.values[::2]), "fc": r(g.da_fc.values[::2]), "mid": r(g.real), "bs": r(g.basis_fc), "rc": r(g.recent),
                        "u": r(g[C.RESPONSE].values.T * 1000, 0), "ue": r(daily.loc[D].values, 5),
                        "ap": an(D, "pm", "price"), "aa": an(D, "am", "fc"), "am": an(D, "pm", "fc")})
        s, sp = float(x["soc"][-1]), x["ends"]
    use = {k: v for k, v in carry.items() if k >= FIRST[:7]}
    dump("days", {"rho": use, "days": out})
    return out


def accept_files(days):
    a = pd.read_parquet(DATA / "accept.parquet")
    idx = pd.concat([pd.DataFrame({"day": d["d"], "t": pd.date_range(pd.Timestamp(d["t0"], unit="s", tz="UTC"), periods=len(d["mid"]), freq="30min")})
                     for d in days])
    for i, reg in enumerate(REGIONS):
        x = idx.merge(a[a.region == reg], on="t", how="left").fillna({"of": 0, "op": 0, "bf": 0, "bp": 0})
        dump(f"accept/{i}", {d: [r(g.of, 3), r(g.op, 1), r(g.bf, 3), r(g.bp, 1)] for d, g in x.groupby("day")})


# ---------------------------------------------------------------- real fleet
def fleet():
    m = pd.read_csv(RES / "fleet_monthly.csv")
    u = pd.read_csv(RES / "fleet_units.csv")
    m = m.merge(u[["bmUnit", "mw", "duration"]], on="bmUnit")
    m = m[(m.mw >= 5) & (m.days > 0)]
    m["bm"] = m.offer + m.bid
    def index(g):
        w = (g.mw * g.days).sum() / 365
        return pd.Series({k: g[k].sum() / w for k in ("sched", "bm", "response", "reserve")} | {"mw": (g.mw * g.days).sum() / g.days.max(),
                         "cycles": g.dis.sum() / (g.mw * g.duration * g.days).sum(), "dur": (g.duration * g.mw).sum() / g.mw.sum(), "units": len(g)})
    mon = m.groupby("month").apply(index, include_groups=False)
    y = m[m.month >= FIRST[:7]]
    a = y.groupby("bmUnit").agg(sched=("sched", "sum"), bm=("bm", "sum"), response=("response", "sum"), reserve=("reserve", "sum"),
                                dis=("dis", "sum"), days=("days", "sum")).join(u.set_index("bmUnit"))
    a = a[(a.days >= 250) & (a.dis > 0) & a.duration.between(.6, 6)]
    for k in ("sched", "bm", "response", "reserve"):
        a[k] = a[k] / a.mw / a.days * 365
    a["total"] = a[["sched", "bm", "response", "reserve"]].sum(axis=1)
    a["cycles"] = a.dis / a.mw / a.duration / a.days
    a = a[a.total > 5000].sort_values("total", ascending=False)
    a["party"] = a.party.fillna("").str.title().str.replace(r"\s+(Limited|Ltd\.?|Plc|Llp)\b\.?", "", regex=True)
    cols = ["name", "party", "mw", "duration", "region", "sched", "bm", "response", "reserve", "total", "cycles", "days"]
    units = [[i] + [round(v, 2) if isinstance(v, float) and abs(v) < 1000 else round(v) if isinstance(v, float) else v if isinstance(v, str) else float(v)
                    if pd.notna(v) else None for v in x] for i, x in zip(a.index, a[cols].astype(object).where(a[cols].notna(), None).values.tolist())]
    p = a.assign(w=a.mw * a.total).groupby("party").agg(units=("mw", "size"), mw=("mw", "sum"), w=("w", "sum"), dur=("duration", "mean"))
    p["total"] = p.w / p.mw
    p = p[p.mw >= 50].sort_values("total", ascending=False)
    months = [{"m": k, **{c: round(float(v), 2 if c in ("cycles", "dur") else 0) for c, v in x.items()}} for k, x in mon.iterrows()]
    return a, {"months": months, "cols": ["id"] + cols, "units": units,
               "parties": [[k, int(x.units), round(x.mw), round(x.total), round(x.dur, 2)] for k, x in p.iterrows()], "index": INDEX}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    runs = pickle.load(open(DATA / "runs.pkl", "rb"))
    pol = {k[1]: v for k, v in runs.items() if k[0] == "policy"}
    model, lean = pol["model"], pol["model, no reserve"]
    def monthly(df, cols=STREAMS + ["total", "cycles"]):
        g = df.groupby(df.index.strftime("%Y-%m"))[cols].mean()
        return {"m": list(g.index)} | {c: r(g[c] * (1 if c == "cycles" else 365), 2 if c == "cycles" else 0) for c in cols}
    cum = {k: r(pol[k].total.cumsum(), 0) for k in ("model", "model, no reserve", "day-ahead only", "fixed times", "always DC", "perfect")}
    a, fl = fleet()
    # share of real units of similar duration that the backtest beats
    peers = a[a.duration.between(1.5, 3)]
    best = {k: float((peers.total < periods(d)["test"]["total"]).mean()) for k, d in (("model", model), ("no reserve", lean))}
    fl["peers"] = {"n": len(peers), "mean": round(float(np.average(peers.total, weights=peers.mw))), "median": round(float(peers.total.median())),
                   "top": round(float(peers.total.quantile(.9))), "beaten": best}
    from forecast import eac_blocks
    eb = eac_blocks()
    y = eb[eb.day >= FIRST]
    price = {p: r(y[y["product"] == p].groupby("blk").price.mean().reindex(range(6)), 2) for p in C.PRODUCTS}
    eb["m"] = eb.day.dt.strftime("%Y-%m")
    ms = sorted(m for m in eb.m.unique() if "2024-04" <= m <= f"{model.index[-1]:%Y-%m}")
    am = eb.groupby(["product", "m"]).agg(price=("price", "mean"), mw=("mw", "mean"))
    anc = {"months": ms, "price": {p: r(am.price.loc[p].reindex(ms)) for p in C.PRODUCTS}, "mw": {p: r(am.mw.loc[p].reindex(ms), 0) for p in C.PRODUCTS}, "block": price}
    f = load("freq")
    f["m"] = f.t.dt.strftime("%Y-%m")
    anc["energy"] = {p: round(float(f[f.t >= FIRST][p].mean()), 4) for p in C.RESPONSE}
    # what the battery holds in 2026: MW-hours share per product and block, value per product
    test = model.loc[FIRST:]
    anc["earned"] = {p: round(float(test[p].mean() * 365)) for p in C.PRODUCTS}
    anc["earned_lean"] = {p: round(float(lean.loc[FIRST:][p].mean() * 365)) for p in C.PRODUCTS}
    # spreads by month and price shape
    da = load("da")
    da["loc"] = da.t.dt.tz_convert("Europe/London")
    da["m"], da["h"] = da["loc"].dt.strftime("%Y-%m"), da["loc"].dt.hour
    da["d"] = da["loc"].dt.date
    da = da[(da.m >= "2024-10") & (da.m <= ms[-1])]
    sh = da.pivot_table(index="m", columns="h", values="da", aggfunc="mean")
    dd = da.groupby(["m", "d"]).da.apply(lambda x: x.nlargest(2).mean() - x.nsmallest(2).mean()).groupby("m").mean()
    sc = json.loads((RES / "forecast_scores.json").read_text())
    pda = pd.read_parquet(DATA / "pred_da.parquet").dropna(subset=["da"])
    pda = pda[pda.day <= model.index[-1]]
    pda["m"] = pda.day.dt.strftime("%Y-%m")
    fm = pda.groupby("m").apply(lambda g: pd.Series({"model": (g.da_fc - g.da).abs().mean(), "yesterday": (g.da_l1 - g.da).abs().mean()}), include_groups=False)
    carry = json.loads((DATA / "carry.json").read_text())
    dump("summary", {
        "asof": f"{model.index[-1]:%Y-%m-%d}", "split": SPLIT, "regions": REGIONS,
        "policies": {k: periods(v) for k, v in pol.items()},
        "region": {k[1]: periods(v) for k, v in runs.items() if k[0] == "region"},
        "region_lean": {k[1]: periods(v) for k, v in runs.items() if k[0] == "region, no reserve"},
        "duration": {str(k[1]): periods(v) for k, v in runs.items() if k[0] == "duration"} | {"2.0": periods(model)},
        "duration_lean": {str(k[1]): periods(v) for k, v in runs.items() if k[0] == "duration, no reserve"} | {"2.0": periods(lean)},
        "duration_perfect": {str(k[1]): periods(v) for k, v in runs.items() if k[0] == "duration, perfect"} | {"2.0": periods(pol["perfect"])},
        "monthly": monthly(model), "monthly_lean": monthly(lean), "monthly_perfect": monthly(pol["perfect"]), "monthly_lean_bm": monthly(runs["region, no reserve", "Midlands and East"]),
        "days": [f"{d:%Y-%m-%d}" for d in model.index], "cum": cum, "daily": r(model.total, 1),
        "fleet": fl, "ancillary": anc, "shape": {"m": list(sh.index), "v": r(sh.values, 1), "spread": r(dd.reindex(sh.index), 1)},
        "scores": sc, "fc_month": {"m": list(fm.index), "model": r(fm.model), "yesterday": r(fm.yesterday)},
        "carry": carry[max(carry)][:25], "tuning": json.loads((RES / "tuning.json").read_text()), "cm": CM,
    })
    z = json.loads((RES / "zones.json").read_text())
    dump("zones", z)
    s = pd.read_csv(RES / "fleet_units.csv").dropna(subset=["lat"])
    s = s[s.mw >= 5]
    s["total"] = a.total.reindex(s.bmUnit).values
    dump("sites", [[x.bmUnit, x["name"], round(x.mw, 1), round(x.duration, 1), round(x.lat, 3), round(x.lon, 3), int(x.zone) if x.zone == x.zone else None,
                    None if x.total != x.total else round(x.total)] for _, x in s.iterrows()])
    accept_files(days_file())
    print({k: v["test"] for k, v in json.loads((OUT / "summary.json").read_text())["region"].items()})
    print(fl["peers"], fl["parties"][:12], pd.DataFrame(fl["months"]).to_string())


if __name__ == "__main__":
    if "days" in sys.argv:
        days_file()
    else:
        main()
