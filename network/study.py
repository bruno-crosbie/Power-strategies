"""Day-ahead forecast of what is switched off in Scotland and what it costs, scored month by month with models refitted on earlier data only.

  python study.py 2025-01-01 2025-12-31 dev      choices are made here
  python study.py 2026-01-01 2026-12-22 test     scored once
"""
from __future__ import annotations

import json
import sys

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

import model as M
from fetch import DATA
from zones import HERE

LAG = 2                                                               # a full day of accepted volumes is known two days later
FIRST = "2023-06-01"                                                  # the B4, B5 and B6 limits are all present from here


def operator():
    """NESO's wind, demand and solar forecasts as they stood at noon the day before, from the weather engine's files."""
    eng = HERE.parent / "weather-engine" / "results"
    w = pd.read_parquet(eng / "history2_noon.parquet")[["wind_op", "demand_op", "solar_op"]]
    w.index = pd.to_datetime(w.index, utc=True)
    v = pd.concat([pd.read_csv(f) for f in sorted((eng / "live").glob("*.csv"))])
    v = v[(v.issue == "noon") & v.target.isin(["wind", "demand", "solar"])].drop_duplicates(["t", "target"], keep="last")
    v = v.assign(t=pd.to_datetime(v.t, utc=True)).pivot(index="t", columns="target", values="op").rename(columns=lambda c: c + "_op")
    return pd.concat([w, v[v.index > w.index.max()]])[["wind_op", "demand_op", "solar_op"]].astype(float)


def load():
    """Half-hours with the published flows and limits, the operator's forecasts and the actual MW switched off north of each boundary."""
    t = pd.read_parquet(DATA / "table.parquet")
    t = t[t.index.get_level_values(0) >= FIRST]
    cols = [c.split("_") for c in t if c.startswith("dn_")]
    for i in range(6):
        t[f"D{i}"] = 2 * t[[f"dn_{z}_{k}" for _, z, k in cols if int(z) <= min(i, 3)]].sum(axis=1)
    t["wind_off"] = 2 * t[[f"dn_{z}_{k}" for _, z, k in cols if int(z) <= 3 and k == "wind"]].sum(axis=1)
    pay = [f"dng_{z}_{k}" for _, z, k in cols if int(z) <= 3]
    t["pay"] = t[pay].sum(axis=1)
    w = operator()
    loc = w.index.tz_convert("Europe/London")
    a = []
    for half in (0, 1):
        x = w.copy()
        x["d"], x["sp"] = loc.strftime("%Y-%m-%d"), loc.hour * 2 + half + 1
        a.append(x)
    a = pd.concat(a).drop_duplicates(["d", "sp"]).set_index(["d", "sp"])
    return t.join(a)


def daily(t):
    """One row per day: MWh switched off, payments, replacement price and the cost published by NESO."""
    g = t.groupby(level=0)
    d = pd.DataFrame({"mwh": g.D3.sum() / 2, "wind_mwh": g.wind_off.sum() / 2, "pay": g.pay.sum(), "pg": g.upg_gas.sum() / g.up_gas.sum()})
    return d.join(pd.read_parquet(DATA / "days.parquet"), how="left")


def features(t):
    x = pd.DataFrame(index=t.index)
    for b in M.BOUNDS:
        x["f" + b], x["l" + b] = t["flow_" + b], t["lim_" + b].where(t["lim_" + b] < 9999)
        x["e" + b] = x["f" + b] - x["l" + b]
    for c in ("wind_op", "demand_op", "solar_op"):
        x[c] = t[c]
    x["sp"] = t.index.get_level_values(1)
    return x


def run(a, b, months=12, log=True):
    t = load()
    day = pd.Index(t.index.get_level_values(0))
    y = t[[f"D{i}" for i in range(6)]].to_numpy(float)
    X = features(t)
    out, pars, start = [], {}, None
    for m in pd.period_range(a, b, freq="M"):
        m0, m1 = str(m.start_time.date()), str(m.end_time.date())
        known = str((m.start_time - pd.Timedelta(days=LAG)).date())
        tr = (day >= str((m.start_time - pd.DateOffset(months=months)).date())) & (day < known) & t.up_gas.notna().to_numpy()
        te = (day >= m0) & (day <= min(m1, b))
        p = M.fit(t[tr], y[tr], start)
        start = p["v"]
        n_tr, n_te = M.needs(t[tr], p), M.needs(t[te], p)
        phys = pd.Series(n_te.max(1), index=t.index[te])
        # challengers
        lin_c = ["wind_op", "demand_op", "solar_op"]
        L = make_pipeline(StandardScaler(), RidgeCV(np.logspace(-2, 3, 11))).fit(X.loc[tr, lin_c].ffill().fillna(0), y[tr, 3])
        G = lgb.LGBMRegressor(n_estimators=300, learning_rate=0.03, num_leaves=15, min_child_samples=300, subsample=0.7, subsample_freq=1, colsample_bytree=0.7, objective="l2",
                              verbose=-1, n_jobs=2, seed=1)
        Xt, Xe = X[tr].assign(phys=n_tr.max(1), n0=n_tr[:, 0], n1=n_tr[:, 1]), X[te].assign(phys=n_te.max(1), n0=n_te[:, 0], n1=n_te[:, 1])
        G.fit(Xt, y[tr, 3] - Xt.phys)
        o = pd.DataFrame({"act": y[te, 3], "act0": y[te, 0], "act1": y[te, 1], "phys": phys, "need0": n_te[:, 0], "need1": np.maximum(n_te[:, 0], n_te[:, 1]),
                          "raw": np.maximum(X.loc[te, ["eB2", "eB4", "eB5", "eB6", "eB7", "eB7a"]].max(axis=1).fillna(0), 0),
                          "lin": np.clip(L.predict(X.loc[te, lin_c].ffill().fillna(0)), 0, None), "tree": np.clip(phys + G.predict(Xe), 0, None)}, index=t.index[te])
        out.append(o)
        pars[str(m)] = {k: np.round(p[k], 2).tolist() for k in ("slope", "margin", "sigma")}
        if log:
            print(m, tr.sum(), pars[str(m)], round(float(p["loss"])), flush=True)
    return t, pd.concat(out), pars


def nw_t(x, lags=7):
    """t value of the mean of a daily series, allowing for correlation over a week (Newey-West)."""
    x = np.asarray(x, float)
    e, n = x - x.mean(), len(x)
    v = e @ e / n + 2 * sum((1 - k / (lags + 1)) * (e[k:] @ e[:-k]) / n for k in range(1, lags + 1))
    return x.mean() / np.sqrt(v / n)


def score(t, o):
    """Daily errors for MWh and pounds against simple rules."""
    D = daily(t)
    d = o.groupby(level=0)[["act", "phys", "raw", "lin", "tree"]].sum() / 2
    d["last"], d["week"] = D.mwh.shift(LAG), D.mwh.shift(LAG).rolling(7).mean()
    # cost per MWh switched off: paid to generators plus replacement gas, average of the last 14 known days, scaled to NESO's published cost
    unit = (D.pay + D.mwh * D.pg).shift(LAG).rolling(14).sum() / D.mwh.shift(LAG).rolling(14).sum()
    est = D.pay + D.mwh * D.pg
    lag = 10                                                          # NESO publishes daily costs about nine days late
    scale = D.thermal_gbp.where(est.notna()).shift(lag).rolling(180, min_periods=60).sum() / est.where(D.thermal_gbp.notna()).shift(lag).rolling(180, min_periods=60).sum()
    c = pd.DataFrame({k: d[k] * unit * scale for k in ("phys", "raw", "lin", "tree")})
    c["last"], c["week"] = est.shift(LAG) * scale, est.shift(LAG).rolling(7).mean() * scale
    c["act"] = D.thermal_gbp
    c["explained"] = est * scale
    return d, c.reindex(d.index)


def table(d, act="act", ref="week"):
    d = d.dropna()
    e = d.drop(columns=act).sub(d[act], axis=0).abs()
    return pd.DataFrame({"mae": e.mean(), "bias": d.drop(columns=act).sum() / d[act].sum() - 1, "r2": [1 - ((d[k] - d[act]) ** 2).sum() / ((d[act] - d[act].mean()) ** 2).sum() for k in e],
                         "t_vs_" + ref: [nw_t(e[ref] - e[k]) if k != ref else np.nan for k in e], "days": len(d)})


if __name__ == "__main__":
    a, b, tag = sys.argv[1:4]
    t, o, pars = run(a, b, int(sys.argv[4]) if len(sys.argv) > 4 else 12)
    d, c = score(t, o)
    print("half-hour MAE, MW", o[["phys", "raw", "lin", "tree"]].sub(o.act, axis=0).abs().mean().round(0).to_dict(), "mean", round(o.act.mean()))
    print("MWh a day\n", table(d).round(3), "\npounds a day\n", table(c.dropna()).round(3))
    o.astype("float32").to_parquet(DATA / f"pred_{tag}.parquet")
    d.join(c.add_prefix("c_")).to_parquet(DATA / f"daily_{tag}.parquet")
    (HERE / "results").mkdir(exist_ok=True)
    json.dump({"period": [a, b], "half_hour_mae": o[["phys", "raw", "lin", "tree"]].sub(o.act, axis=0).abs().mean().round(1).to_dict(), "mwh": table(d).round(4).to_dict("index"),
               "gbp": table(c).round(4).to_dict("index"), "parameters": pars}, open(HERE / "results" / f"score_{tag}.json", "w"), indent=1, default=float)
