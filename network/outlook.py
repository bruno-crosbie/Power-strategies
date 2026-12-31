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
TREE = dict(n_estimators=250, learning_rate=0.03, num_leaves=15, min_child_samples=150, subsample=0.7, subsample_freq=1, colsample_bytree=0.6, verbose=-1, n_jobs=4, seed=1)
ZW = {s: v[2] for s, v in W.SITES.items()}


def power(v):
    """Share of capacity produced at a wind speed at 100 m: fleet-average curve with storm shutdown."""
    return np.clip(1 / (1 + np.exp(-(v - 8.8) / 1.55)) - 0.01, 0, 1) * (1 - 1 / (1 + np.exp(-(v - 26) / 1.2)))


def load_wind(lead, first=None):
    """Zone wind power by hour for forecasts made on the morning lead days before delivery. The run used started at midnight UTC lead + 1 days before delivery."""
    out = []
    for f in sorted(W.OUT.glob("20??-??-??.npy")):
        day = pd.Timestamp(f.stem) + pd.Timedelta(days=lead + 1)
        if first and day < pd.Timestamp(first):
            continue
        t = pd.date_range(day - pd.Timedelta(hours=1), periods=25, freq="h", tz="UTC")               # covers the UK day in winter and summer
        h = (t - pd.Timestamp(f.stem, tz="UTC")).total_seconds().to_numpy() / 3600
        s = np.load(f).astype("f4")
        i = np.clip(np.searchsorted(W.HOURS, h, side="right") - 1, 0, len(W.HOURS) - 2)
        w = ((h - W.HOURS[i]) / (W.HOURS[i + 1] - W.HOURS[i]))[:, None, None]
        v = s[i] * (1 - w) + s[i + 1] * w                              # hour x member x site
        p = power(v)
        x = {}
        for z in range(4):
            q = p[:, :, [k for k, n in enumerate(W.SITES) if ZW[n] == z]].mean(2)
            x[f"w{z}"], x[f"s{z}"] = q.mean(1), q.std(1)
        x["moray"], x["sea"], x["vmax"] = p[:, :, 2].mean(1), p[:, :, 5].mean(1), v.mean(1).max(1)
        x = pd.DataFrame(x, index=t.tz_convert("Europe/London"))
        x = x[x.index.strftime("%Y-%m-%d") == f"{day:%Y-%m-%d}"]
        out.append(x.assign(d=x.index.strftime("%Y-%m-%d"), hour=x.index.hour))
    return pd.concat(out).dropna()


def frame(x, t, lead):
    """Hourly rows with weather by zone, the limits of the last day published before the forecast is made, and the fleet's recent size."""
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
    D = S.daily(t)
    y = t.D3.groupby([t.index.get_level_values(0), (t.index.get_level_values(1) - 1) // 2]).mean()
    y.index.names = ["d", "hour"]
    res, rows = {}, []
    for lead in LEADS:
        x = frame(load_wind(lead), t, lead).set_index(["d", "hour"])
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
            g = lgb.LGBMRegressor(**TREE)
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
