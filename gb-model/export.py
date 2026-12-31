"""Write docs/market-model/data: input days for the browser model, station table, and test results.

  python export.py            days to tomorrow use the system operator's wind and demand forecasts where the weather engine has none
"""
import json
import warnings

import numpy as np
import pandas as pd

import build
import model
import study
from build import CABLES, EFF, ELEXON_FORECASTS, MARKETS, UK
from fetch import ELEXON, get, utc

warnings.filterwarnings("ignore")
OUT = build.ROOT.parent / "docs" / "market-model" / "data"
D = pd.Timedelta(days=1)
NAMES = {"PEMB": "Pembroke", "STAY": "Staythorpe", "WBURB": "West Burton B", "CARR": "Carrington", "GRAI-": "Grain", "SCCL": "Saltend", "SEAB": "Seabank", "KEAD-": "Keadby",
         "MRWD": "Marchwood", "SPLN": "Spalding", "EECL": "Enfield", "CDCL": "Cottam Development Centre", "CNQPS": "Connah's Quay", "DIDCB": "Didcot B", "DAMC": "Damhead Creek",
         "ROCK": "Rocksavage", "RYHPS": "Rye House", "SHBA": "South Humber Bank", "COSO": "Coryton", "LAGA": "Langage", "LBAR-1G": "Little Barford turbine", "LBAR": "Little Barford",
         "MEDP": "Medway", "PEHE": "Peterhead", "SVRP": "Severn", "SUTB": "Sutton Bridge", "HUMR": "Immingham", "GYAR": "Great Yarmouth", "KLYN": "King's Lynn", "SHOS": "Shoreham",
         "CORB": "Corby", "PETEM": "Peterborough", "FAWN": "Fawley", "FELL": "Fellside", "GRMO": "Grangemouth", "KILLPG": "Killingholme", "INDQ": "Indian Queens", "COWE": "Cowes",
         "TAYL": "Taylor's Lane", "DIDC": "Didcot turbine", "DRAXX": "Drax turbine", "WBUGT": "West Burton turbine", "KEADGT": "Keadby turbine", "GRAI": "Grain turbine", "BRGG": "Brigg", "BAGE": "Baglan"}


def station(u):
    c = u.split("_")[-1] if u.count("_") == 1 else u.split("_", 1)[-1]
    for k, v in NAMES.items():
        if c.startswith(k):
            n = c[len(k):].strip("-P").replace("-", " ").strip()
            return f"{v} {n}".strip()
    return c


def write(name, x):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.json").write_text(json.dumps(x, separators=(",", ":"), default=float))


def r(x, n=0):
    return [None if not np.isfinite(v) else (int(round(v)) if n == 0 else round(float(v), n)) for v in np.asarray(x, float)]


# ---------------------------------------------------------------- inputs to tomorrow
def extended():
    w = build.history("auction")
    w.index = w.index.astype("datetime64[ns, UTC]")
    now = pd.Timestamp.now(tz="UTC")
    end = (now.tz_convert(UK).normalize() + pd.Timedelta(days=2)).tz_convert("UTC")
    idx = pd.date_range(w.index[-1] + pd.Timedelta(hours=1), end, freq="h", inclusive="left")
    if not len(idx):
        return w, None
    f = {}
    for k, (ds, col, extra) in ELEXON_FORECASTS.items():
        rows = []
        for s in pd.date_range(idx[0].floor("D") - D, now, freq="D"):
            rows += get(f"{ELEXON}/datasets/{ds}", {"publishDateTimeFrom": f"{s:%F}T00:00Z", "publishDateTimeTo": f"{s + D:%F}T00:00Z", **extra}).json()["data"]
        x = pd.DataFrame(rows)
        x["t"], x["issued"] = utc(x.startTime), utc(x.publishTime)
        # as issued by 09:00 on the day before delivery
        cut = (build.local_day(pd.DatetimeIndex(x.t)) - D + pd.Timedelta(hours=9)).tz_localize(UK).tz_convert("UTC")
        x = x[np.asarray(pd.DatetimeIndex(x.issued) <= cut)]
        f[k] = x.sort_values("issued").drop_duplicates("t", keep="last").set_index("t")[col].astype(float).resample("h").mean().reindex(idx)
    e = pd.DataFrame({"wind_p": f["wind"], "demand_p": f["demand"], "wind_op": f["wind"], "demand_op": f["demand"]}, idx)
    s = w.solar_p
    e["solar_p"] = [s.get(t - D, s.get(t - 2 * D, s.get(t - 3 * D, 0.))) for t in idx]
    return pd.concat([w, e]), idx[0]


def days():
    w, first = extended()
    build.history = lambda issue: w
    q = pd.read_csv(study.RES / "parameters.csv", index_col=0)
    f0 = build.forecast(build.units("2024-01-01"), "auction")
    _, av, _ = build.outage_days()
    last = f0.dropna(subset=["wind", "demand"]).day.max()
    want = sorted(set(pd.date_range(last - 44 * D, last)) | {pd.Timestamp(d) for d in (
        "2024-12-12", "2025-01-08", "2025-01-22", "2025-05-25", "2025-08-04", "2026-01-06", "2026-03-04", "2026-06-24", "2026-07-15")})
    out, par, eff = [], {}, {}
    for d in want:
        s = f"{max(k for k in q.index if k <= str(d.date()))}"
        u = pd.read_parquet(study.RUN / f"units_{s.replace('-', '')}.parquet")
        x = build.with_units(f0[f0.day == d], u)
        x = x[x[model.COLS].notna().all(axis=1)]
        if len(x) < 23:
            continue
        p = q.loc[s].values
        o = model.clear(x, p)
        par[s] = [round(v, 4) for v in p]
        e = u.used.reindex(av.columns)
        eff[s] = {c: [round(float(u.used[c]), 3), int(u.always[c]), round(float(u.load[c]), 3)] for c in u.index}
        z = x.iloc[0]
        a = av.loc[d]
        out.append({"d": str(d.date()), "q": s, "op": bool(first is not None and x.index[0] >= first), "hr": [int(h) for h in x.index.tz_convert(UK).hour],
                    "demand": r(x.demand), "wind": r(x.wind), "nuclear": r(x.nuclear), "hydro": r(x.hydro), **{f"p_{m}": r(x[f"p_{m}"], 1) for m in MARKETS},
                    **{k: round(float(z[k]), 2) for k in ("F", "gas", "carbon", "must", "bio", "coal", "ps", "bat")},
                    "g": r([z[f"g{j}"] for j in range(len(EFF))]), "cab": r([z[c] for c in CABLES]),
                    "da": r(x.da, 2), "mid": r(x["mid"], 2), "py": r(o.price, 2), "av": {c: int(a[c]) for c in av.columns if a[c] > 0}})
    write("days", {"eff": list(EFF), "cables": list(CABLES), "markets": MARKETS, "mk": [int(v) for v in model.MK], "names": model.NAMES, "par": par, "units": eff,
                   "station": {c: station(c) for c in av.columns}, "days": out})
    return out


def results():
    load = lambda n: json.loads((study.RES / f"{n}.json").read_text())
    s, v, c = load("score_2025-2026"), load("score_2024"), load("checks")
    o = study.runs("explain")
    h = build.outturn()
    x = o[["price", "gas", "imports"]].copy()
    x["mid"], x["gas_act"], x["imp_act"] = h["mid"], (h.ccgt + h.ocgt) / 1e3, h.imports / 1e3
    x = x[x.index >= "2025-01-01"]
    dly = x.groupby(build.local_day(x.index))[["price", "mid"]].mean()
    p = pd.read_parquet(study.RUN / "scored_2025-2026.parquet")
    e = {n: (p[f"f_{n}"] - p.da).abs().groupby(p.index.tz_convert(UK).hour).mean() for n in ("naive", "linear_lags", "trees", "trees_stack", "stackL")}
    t = pd.read_parquet(study.RUN / "trade_daily.parquet").pnl
    wk = x[(x.index >= "2025-01-06") & (x.index < "2025-01-13")], x[(x.index >= "2026-11-16") & (x.index < "2026-11-23")]
    u = pd.read_parquet(study.RUN / "units_20261001.parquet").sort_values("used", ascending=False)
    u = u[(u.mw >= 100)]
    write("results", {"test": s, "val": v, "checks": c, "daily": {"d": [str(k.date()) for k in dly.index], "model": r(dly.price, 1), "real": r(dly["mid"], 1)},
                      "hours": {n: r(z, 2) for n, z in e.items()}, "trade": {"d": [str(k.date()) for k in t.index], "cum": r(t.cumsum())},
                      "weeks": [{"t": [int(k.timestamp() * 1000) for k in w.index], **{a: r(w[a], 1) for a in ("price", "mid", "gas", "gas_act", "imports", "imp_act")}} for w in wk],
                      "units": [{"n": station(k), "c": k, "f": z.fuel, "mw": int(z.mw), "run": round(z.run, 3), "load": round(z.load, 3), "eff": round(z.used, 3), "always": bool(z.always)} for k, z in u.iterrows()]})


if __name__ == "__main__":
    d = days()
    results()
    print(len(d), "days,", d[-1]["d"], "operator forecast" if d[-1]["op"] else "", d[-1]["py"])
    for f in OUT.glob("*.json"):
        print(f.name, f.stat().st_size // 1000, "kB")
