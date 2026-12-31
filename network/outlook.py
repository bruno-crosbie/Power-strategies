"""Outlook 1 to 6 days ahead, made in the morning: wind forecasts at 13 Scottish points and the latest published limits give MWh switched off per day.

  python outlook.py 2025-04-01 2025-12-31 dev
"""
from __future__ import annotations

import json
import sys

import lightgbm as lgb
import numpy as np
import pandas as pd

import study as S
import winds as W
from fetch import DATA
from zones import HERE

LEADS = range(1, 7)
MODEL = "ecmwf_ifs025"
ZW = {s: v[2] for s, v in W.SITES.items()}


def power(v):
    """Share of capacity produced at a wind speed at 100 m: fleet-average curve with storm shutdown."""
    return np.clip(1 / (1 + np.exp(-(v - 8.8) / 1.55)) - 0.01, 0, 1) * (1 - 1 / (1 + np.exp(-(v - 26) / 1.2)))


def wind(raw, lead):
    """Zone wind power and storm speed for forecasts made on the morning lead days before delivery (run at least lead + 1 days old)."""
    v = pd.DataFrame({s: raw[f"{s}|{lead + 1}"] for s in W.SITES})
    x = pd.DataFrame({f"w{z}": power(v[[s for s in ZW if ZW[s] == z]]).mean(axis=1) for z in range(4)})
    x["moray"], x["sea"] = power(v["Moray Firth"]), power(v["Seagreen"])
    x["vmax"] = v.max(axis=1)
    loc = x.index.tz_convert("Europe/London")
    x["d"], x["hour"] = loc.strftime("%Y-%m-%d"), loc.hour
    return x.dropna()


def frame(raw, t, lead):
    """Hourly rows with weather by zone, the limits of the last day published before the forecast is made, and the fleet's recent size."""
    x = wind(raw, lead)
    lim = t[["lim_B2", "lim_B4", "lim_B5", "lim_B6", "lim_B7a"]].where(lambda z: z < 9999).groupby(level=0).mean()
    lim.index = (pd.to_datetime(lim.index) + pd.Timedelta(days=lead)).strftime("%Y-%m-%d")       # on day D-lead the limits of day D-lead are known
    dt = pd.to_datetime(x.d)
    x["month"], x["wd"] = np.cos(2 * np.pi * dt.dt.dayofyear / 365.25), (dt.dt.dayofweek >= 5).astype(int)
    big = t["pn_total"].groupby(level=0).max().rolling(60, min_periods=20).max()
    big.index = (pd.to_datetime(big.index) + pd.Timedelta(days=lead + 1)).strftime("%Y-%m-%d")
    return x.join(lim, on="d").join(big.rename("fleet"), on="d")


def main(a, b, tag):
    t = S.load()
    t["pn_total"] = t[[c for c in t if c.startswith("pn_") and c.endswith("wind") and int(c[3]) <= 3]].sum(axis=1)
    raw = pd.concat([pd.read_parquet(f) for f in sorted((DATA / "wind").glob(MODEL + "*.parquet"))])
    D = S.daily(t)
    y = t.D3.groupby([t.index.get_level_values(0), (t.index.get_level_values(1) - 1) // 2]).mean()
    y.index.names = ["d", "hour"]
    res, rows = {}, []
    for lead in LEADS:
        x = frame(raw, t, lead).set_index(["d", "hour"])
        x = x[~x.index.duplicated()]
        z = x.join(y.rename("y"), how="inner")
        d = z.index.get_level_values(0)
        P = []
        for m in pd.period_range(a, b, freq="M"):
            known = str((m.start_time - pd.Timedelta(days=lead + 1)).date())
            tr, te = d < known, (d >= str(m.start_time.date())) & (d <= min(str(m.end_time.date()), b))
            if not te.any():
                continue
            X = z.drop(columns="y").assign(hour=z.index.get_level_values(1))
            g = lgb.LGBMRegressor(n_estimators=250, learning_rate=0.03, num_leaves=15, min_child_samples=150, subsample=0.7, subsample_freq=1, colsample_bytree=0.6, verbose=-1, n_jobs=4, seed=1)
            g.fit(X[tr], z.y[tr])
            P.append(pd.Series(np.clip(g.predict(X[te]), 0, None), index=z.index[te]))
        p = pd.concat(P)
        day = pd.DataFrame({"act": y.reindex(p.index).groupby(level=0).sum(), "outlook": p.groupby(level=0).sum()})
        day["week"] = D.mwh.shift(lead + 1).rolling(7).mean().reindex(day.index)
        day["last"] = D.mwh.shift(lead + 1).reindex(day.index)
        res[lead] = S.table(day).round(4).to_dict("index")
        rows.append(day.assign(lead=lead))
        print(lead, {k: (round(v["mae"]), round(v["r2"], 3), round(v["t_vs_week"], 1)) for k, v in res[lead].items()}, len(day), flush=True)
    pd.concat(rows).to_parquet(DATA / f"outlook_{tag}.parquet")
    json.dump(res, open(HERE / "results" / f"outlook_{tag}.json", "w"), indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:4])
