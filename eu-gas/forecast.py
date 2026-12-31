"""Current forecast, refill sums, country view and page data. Writes docs/eu-gas/data.json and one row of data/forecast_log.csv."""
import json, sys
import numpy as np, pandas as pd
from model import *
from score import summary
DOCS = Path(__file__).parents[1] / "docs/eu-gas"; V = "V5"
MT, CARGO = 15.2, 1.05                       # TWh per million tonnes of LNG and per cargo, gross calorific value
YAMAL = 14.2 * MT / 334                      # TWh/d: 14.2 Mt from Yamal reached EU ports in January to November 2026
SM3 = 11.111 / 1e3                           # TWh per million cubic metres of Norwegian gas
PIPES = ["norway", "north_africa", "tap", "uk", "ukraine", "russia"]
r1 = lambda v, n=2: [None if x != x else round(float(x), n) for x in v]


def refill(d):
    s = d[d.index.month.isin(range(4, 11))]; y = s.groupby(s.index.year)[["call", "lng"]].sum(min_count=200)
    return y


def cold_day(d, beta, a, winter, cap):
    """Highest daily call in each past winter's weather, January to March, and the largest draws seen at each storage level."""
    o, e = pd.Timestamp(winter + 1, 1, 5), pd.Timestamp(winter + 1, 3, 31); idx = pd.date_range(o, e); q = {}
    for k, (t, w) in replays(d, o, e, winter).items():
        h = np.maximum(BASE - t, 0); q[k] = pd.Series((features(idx, h[1:], h[:-1], w[1:]) @ beta).values + a, idx)
    q = pd.DataFrame(q); late = q[q.index >= pd.Timestamp(winter + 1, 2, 1)]
    x = d.loc["2016":]; bins = [0, 20, 30, 40, 50, 60, 70, 100]
    env = x.groupby(pd.cut(x.pct, bins), observed=False).draw.max()
    return {"peak_median": round(late.max().median(), 1), "peak_worst": round(late.max().max(), 1), "peak_worst_year": int(late.max().idxmax()),
            "draws": [[f"{bins[i]} to {bins[i+1]}", round(v, 1)] for i, v in enumerate(env)]}


def demand():
    j = pd.read_csv(DATA / "consumption.csv", parse_dates=["month"]).set_index("month").EU.dropna()
    d = load(); m = d.hdd.resample("MS").sum(); w = pd.concat([j, m], axis=1, keys=["c", "h"]).dropna().query("index>='2014-10-01'")
    w = w[w.index.month.isin([10, 11, 12, 1, 2, 3])]; w["win"] = np.where(w.index.month >= 10, w.index.year, w.index.year - 1)
    n = w.groupby("win").size(); w = w[w.win.isin(n[n == 6].index)]
    X = pd.get_dummies(w.win).astype(float); b = np.linalg.lstsq(np.c_[w.h, X.values], w.c.values, rcond=None)[0]
    H = w.groupby("win").h.sum(); norm = H.loc[2016:].mean()
    return {"per_hdd": round(b[0], 3), "winters": [[int(k), round(float(g.c.sum())), round(float(g.c.sum() - b[0] * (H[k] - norm)))] for k, g in w.groupby("win")]}


def main():
    d = load(); last = d.storage.last_valid_index(); d = d.loc[:last]; o = last + pd.Timedelta(days=1); winter = int(o.year if o.month >= 10 else o.year - 1)
    end = pd.Timestamp(winter + 1, 3, 31); cap = d.capacity[last]; pc = 100 / cap
    f = run(d, o, winter, V); idx = f["paths"].index; n = len(idx)
    z = np.random.default_rng(1).standard_normal(400) * f["sd"]
    S = f["paths"].values[:, :, None] + z[None, None, :] * np.arange(1, n + 1)[:, None, None]
    q = np.maximum(np.quantile(S.reshape(n, -1), [.1, .25, .5, .75, .9], axis=1), 0) * pc
    g = pd.read_csv(DATA / "gfs_forecasts.csv", parse_dates=["run", "day"]); g = g[g.run <= o + pd.Timedelta(days=2)]
    g = pd.concat([g[g.run == g.run.max()], g[(g.run == g.day) & (g.day >= o) & (g.day < g.run.max())]]).sort_values("day").temp.values[:11]
    med = f["paths"].iloc[-1]; wx = np.maximum(med.quantile([.1, .5, .9]).values, 0) * pc
    beta = f["beta"]; days = n; cold = beta.hdd + beta.prev
    ban = 1.0 if o >= pd.Timestamp(2027, 1, 1) else (n - (pd.Timestamp(2027, 1, 1) - o).days) / n
    # LNG needed to end March at a target, by weather
    call = {k: float(d.storage[last] - np.quantile(f["paths"].iloc[-1], qq) + f["lng"].sum()) for k, qq in (("mild", .9), ("normal", .5), ("cold", .1))}
    need = [[t] + [round((call[k] - d.storage[last] + t / pc) / n, 2) for k in ("mild", "normal", "cold")] for t in (10, 20, 30, 40)]
    y = refill(d); c = y.call.loc[2025:2026]; start = f["point"]; sum27 = []
    for t in (65, 75, 80, 90):
        inj = t / pc - start; L = inj + c.mean()
        sum27.append({"target": t, "inject": round(inj), "lng": round(L), "low": round(inj + c.min() - (f["p90"] - start)), "high": round(inj + c.max() + (start - f["p10"])), "mt": round(L / MT, 1),
                      "vs26": round((L - y.lng[2026]) / MT, 1), "vsrec": round((L - y.lng.max()) / MT, 1), "cargoes": round(L / CARGO)})
    # countries: share of the EU fall in earlier winters
    a = pd.read_csv(DATA / "countries.csv", parse_dates=["day"]).set_index("day"); C = []
    eu_fall = a.EU.iloc[-1] - f["point"] * pc
    for k in [k for k in a if k != "EU"]:
        fall = lambda col: np.mean([a[col].asof(o - pd.DateOffset(years=i) - pd.Timedelta(days=1)) - a[col].asof(end - pd.DateOffset(years=i)) for i in range(1, 6)])
        C.append([k, round(a[k].iloc[-1], 1), round(float(np.clip(a[k].iloc[-1] - eu_fall * fall(k) / fall("EU"), 0, 100)), 1), round(float(np.mean([a[k].asof(end - pd.DateOffset(years=i)) for i in range(1, 6)])), 1)])
    # season curves
    cur = {}
    for w in range(2016, winter + 1):
        x = d.pct[pd.Timestamp(w, 10, 1):pd.Timestamp(w + 1, 4, 30)]; x = x[~((x.index.month == 2) & (x.index.day == 29))]; cur[w] = r1(x.values, 1)
    dv, un = (pd.read_csv(DATA / f"replay_{k}.csv") for k in ("dev", "unseen")); dv = dv[dv.version == V]
    rep = [[int(r.winter), int(r.month)] + r1([100 * r[k] / r.cap for k in ("actual", "point", "p10", "p90", "B1", "B2")], 1) for _, r in pd.concat([dv, un]).iterrows()]
    sc = {k: {c: {m: (None if v != v else v) for m, v in row.items()} for c, row in summary(t, ["point", "B1", "B2", "B3", "weather", "lngknown", "both", "gfs"]).T.to_dict().items()} for k, t in (("dev", dv), ("unseen", un))}
    d["russia"] = d[["russia_nordstream", "russia_other", "russia_turkstream"]].sum(axis=1, min_count=3)
    m = d.loc["2021":, ["lng", "draw"] + PIPES].resample("MS").mean()
    con = pd.read_csv(DATA / "consumption.csv", parse_dates=["month"]).set_index("month").EU
    m["other"] = con.reindex(m.index) / m.index.days_in_month - m[["lng", "draw"] + PIPES].sum(axis=1)
    us = pd.read_csv(DATA / "us_cargoes.csv")
    L30 = d.lng.rolling(30).mean(); w30 = d.lng[-30:].mean()
    out = {"asof": str(last.date()), "origin": str(o.date()), "end": str(end.date()), "capacity": round(cap, 1), "storage": round(d.storage[last], 1), "pct": round(d.pct[last], 1),
           "avg5": round(np.mean([d.pct[last - pd.DateOffset(years=k)] for k in range(1, 6)]), 1), "year_ago": round(d.pct[last - pd.DateOffset(years=1)], 1),
           "fan": {"days": [str(x.date()) for x in idx], "q": [r1(k, 1) for k in q]}, "point": round(f["point"] * pc, 1), "p10": round(f["p10"] * pc, 1), "p90": round(f["p90"] * pc, 1), "point_twh": round(f["point"]),
           "weather_only": r1(wx, 1), "with_gfs": round(run(d, o, winter, V, gfs=g, spread=False)["point"] * pc, 1), "gfs_temps": r1(g, 1),
           "normal_temps": r1(np.mean([v[0][1:12] for v in replays(d, o, end, winter).values()], axis=0), 1),
           "past_ends": [[y0, round(d.pct[pd.Timestamp(y0, 3, 31)], 1)] for y0 in range(2012, winter + 1)],
           "sens": {"days": days, "degree": round(cold * days * pc, 2), "lng_tenth": round(.1 * days * pc, 3), "mcm10": round(10 * SM3 * days * pc, 3), "yamal": round(YAMAL, 2), "yamal_pts": round(YAMAL * days * ban * pc, 1), "demand1": round(.01 * con.reindex(pd.to_datetime([f"{winter}-01-01", f"{winter}-02-01", f"{winter}-03-01"])).sum() * days / 90 * pc, 2)},
           "lng": {"now30": round(w30, 2), "path": round(float(f["lng"].mean()), 2), "record30": round(L30.max(), 2), "record30_day": str(L30.idxmax().date()), "need": need}, "beta": beta.round(3).to_dict(),
           "refill": {"rows": sum27, "past": [[int(k), round(v.call), round(v.lng)] for k, v in y.loc[2017:].iterrows()], "call": [round(c.min()), round(c.mean()), round(c.max())], "yamal": round(YAMAL * 214), "start": round(start), "p10": round(f["p10"]), "p90": round(f["p90"]), "days": 214, "mt": MT, "lng26": round(y.lng[2026])},
           "countries": C, "seasons": cur, "replay": rep, "scores": sc, "cold": cold_day(d, beta, f["level"], winter, cap), "demand": demand(),
           "supply": {"months": [str(x.date())[:7] for x in m.index], **{k: r1(m[k]) for k in m}}, "us": {"months": list(us.month), "europe": r1(us.europe, 1), "asia": r1(us.asia, 1), "other": r1(us["all"] - us.europe - us.asia, 1)},
           "checks": json.load(open(DATA / "checks.json"))}
    lg = DATA / "forecast_log.csv"; row = {"data_to": out["asof"], "made": str(pd.Timestamp.now("UTC").date()), "target": out["end"], "storage_pct": out["pct"], "p10": out["p10"], "median": out["point"], "p90": out["p90"], "lng_twh_d": out["lng"]["path"]}
    L = pd.read_csv(lg) if lg.exists() else pd.DataFrame(columns=list(row))
    if o.month in (10, 11, 12, 1, 2, 3) and not (L.data_to == row["data_to"]).any(): L = pd.concat([L, pd.DataFrame([row])], ignore_index=True) if len(L) else pd.DataFrame([row]); L.to_csv(lg, index=False)
    out["log"] = L.values.tolist()
    DOCS.mkdir(exist_ok=True); json.dump(out, open(DOCS / "data.json", "w"), separators=(",", ":"), default=float)
    for k in ("pct", "avg5", "point", "p10", "p90", "weather_only", "with_gfs", "gfs_temps", "normal_temps", "past_ends", "sens", "lng", "refill", "countries", "cold", "demand", "scores"): print(k, out[k])


if __name__ == "__main__": main()
