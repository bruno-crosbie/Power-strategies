"""Secondary checks: countries, where US cargoes go, and whether forecast changes lead the TTF price. Writes data/checks.json."""
import glob, json, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd
from model import *
R = Path(sys.argv[1] if len(sys.argv) > 1 else "/home/user")
D = load()
EUR = ["Belgium", "Croatia", "Finland", "France", "Germany", "Greece", "Italy", "Lithuania", "Malta", "Netherlands", "Poland", "Portugal", "Spain", "United Kingdom", "Turkiye", "Turkey"]
ASIA = ["Bangladesh", "China", "India", "Indonesia", "Japan", "Malaysia", "Pakistan", "Philippines", "Singapore", "South Korea", "Taiwan", "Thailand", "Vietnam"]
TWH = 1.037e-3 * 293.071 / 1e3  # million cubic feet to TWh


def countries():
    a = pd.read_parquet(R / "ext/yieldchaser/sdf/data/curated/gie_agsi.parquet")
    a = a[a.series_id.str.endswith("full_pct")].pivot_table(index="period", columns="region", values="value"); a.index = pd.to_datetime(a.index)
    a.columns = a.columns.str.upper(); C = [c for c in a.columns if c != "EU"]; t = pd.read_csv(DATA / "replay_unseen.csv"); rows = []
    def fall(c, w, m): return a[c][origin_date(w, m) - pd.Timedelta(days=1)] - a[c][pd.Timestamp(w + 1, 3, 31)]
    for w in (2023, 2024, 2025):
        for m in (11, 12, 1, 2, 3):
            f = t[(t.winter == w) & (t.month == m)].iloc[0]; o = origin_date(w, m) - pd.Timedelta(days=1)
            eu = D.pct[o] - 100 * f.point / f.cap
            for c in C:
                past = range(2021, w); own = np.mean([fall(c, y, m) for y in past]); ratio = own / np.mean([fall("EU", y, m) for y in past])
                rows.append((w, m, c, a[c][pd.Timestamp(w + 1, 3, 31)], np.clip(a[c][o] - eu * ratio, 0, 100), np.clip(a[c][o] - own, 0, 100)))
    q = pd.DataFrame(rows, columns=["winter", "month", "c", "actual", "model", "own"])
    s = q.assign(model=(q.model - q.actual).abs(), own=(q.own - q.actual).abs()).groupby("c")[["model", "own"]].mean()
    s.loc["All"] = s.mean(); return s.round(1), a


def cargoes():
    T = {}
    for f in glob.glob(str(R / "raw/eia/*.xls")):
        x = pd.read_excel(f, sheet_name="Data 1", header=None); n = x.iloc[2, 1]
        v = pd.Series(pd.to_numeric(x.iloc[3:, 1], errors="coerce").values, index=pd.to_datetime(x.iloc[3:, 0]).dt.to_period("M"))
        k = n.split(" to ")[-1].split(" (")[0].strip() if " to " in n else "TOTAL"; T[k] = v
    T = pd.DataFrame(T).fillna(0) * TWH
    m = pd.DataFrame({"europe": T[[c for c in EUR if c in T]].sum(axis=1), "asia": T[[c for c in ASIA if c in T]].sum(axis=1), "all": T.drop(columns="TOTAL", errors="ignore").sum(axis=1)})
    if "TOTAL" in T: print("total check", (m["all"] / T.TOTAL).loc["2020":].describe()[["min", "max"]].round(3).to_dict())
    p = pd.read_csv(R / "ext/Baron-Ling/lng-arbitrage-globe/data/snapshot/prices_monthly.csv"); p.index = pd.PeriodIndex(p.month, freq="M")
    m["gap"] = (p.asia_proxy - p.europe_proxy).shift(1).reindex(m.index); m["share"] = m.europe / m["all"]
    m = m.loc["2018-01":].dropna(); tr, te = m.loc[:"2023-12"], m.loc["2024-01":]
    lo = lambda s: np.log(s.clip(.02, .98) / (1 - s.clip(.02, .98)))
    b = np.polyfit(tr.gap, lo(tr.share), 1); pr = 1 / (1 + np.exp(-np.polyval(b, te.gap)))
    e = {"model": (pr - te.share).abs().mean(), "last month": (m.share.shift(1).loc[te.index] - te.share).abs().mean(), "constant": (tr.share.mean() - te.share).abs().mean()}
    r = {"slope": b[0], "intercept": b[1], "corr_train": tr.gap.corr(tr.share), "corr_test": te.gap.corr(te.share), "errors": e, "n_test": len(te)}
    ball = np.polyfit(m.gap, lo(m.share), 1); r["slope_all"], r["int_all"] = ball
    return r, m


def weekly(o):
    w = o.year if o.month >= 10 else o.year - 1; d = D.copy(); d.loc[o:, ["storage", "draw", "lng", "call", "pct", "temp", "wind", "hdd"]] = np.nan
    return o, run(d, o, w, "V5", spread=False)["point"], D.capacity[o - pd.Timedelta(days=1)]


def trading():
    p = pd.DataFrame(json.load(open(R / "conrad288/north-sea-gas-monitor/data/public/prices.json"))["series"]); p.index = pd.to_datetime(p.date)
    r = np.log(p.close).diff().where(~p.is_roll_day, 0)
    O = [o for w in range(2021, 2027) for o in pd.date_range(pd.Timestamp(w, 11, 1), min(pd.Timestamp(w + 1, 3, 15), pd.Timestamp(2026, 12, 28)), freq="W-WED")]
    with ProcessPoolExecutor(4) as ex: f = pd.DataFrame(ex.map(weekly, O), columns=["o", "f", "cap"]).set_index("o")
    f["pct"] = 100 * f.f / f.cap; f["chg"] = f.pct.diff().where(f.index.to_series().diff().dt.days == 7)
    # Storage and LNG for the day before are published in the evening, so the return starts at the close of the day after the forecast date
    f["next"] = [r[r.index > o + pd.Timedelta(days=1)].iloc[:5].sum() if (r.index > o + pd.Timedelta(days=1)).sum() >= 5 else np.nan for o in f.index]
    f["same"] = [r[(r.index > o - pd.Timedelta(days=7)) & (r.index <= o)].sum() for o in f.index]
    q = f.dropna(); out = {}
    for k in ("next", "same"):
        b = np.polyfit(q.chg, q[k], 1); e = q[k] - np.polyval(b, q.chg); se = np.sqrt((e**2).sum() / (len(q) - 2) / ((q.chg - q.chg.mean())**2).sum())
        out[k] = {"per_point_pct": 100 * b[0], "t": b[0] / se, "n": len(q)}
    return out, f


if __name__ == "__main__":
    s, a = countries(); print(s)
    c, m = cargoes(); print(json.dumps(c, indent=1)); print(m.tail(12).round(2)); print(m.groupby(m.index.year)[["europe", "asia", "all"]].sum().round(0))
    t, f = trading(); print(t); print(f.tail(9).round(3))
    json.dump({"countries": s.reset_index().to_dict("records"), "cargoes": c, "trading": t}, open(DATA / "checks.json", "w"), indent=1, default=float)
    m.drop(columns="gap").reset_index(names="month").astype({"month": str}).round(4).to_csv(DATA / "us_cargoes.csv", index=False)
    f[["pct"]].round(2).to_csv(DATA / "weekly_forecasts.csv")
