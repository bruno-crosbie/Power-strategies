"""Price forecasts, trained walk-forward: each month is predicted by models fitted only on earlier data.

  day-ahead   hourly N2EX price for day D, made at 09:00 UK on D-1 (auction closes 09:50)
  intraday    half-hourly market index minus day-ahead, made at 14:00 on D-1, then corrected during the day
  ancillary   clearing price per product and 4-hour block, made at 09:00 and again at 14:00 on D-1

python forecast.py  fits every month from FIRST and writes data/pred_*.parquet, results/forecast_scores.json.
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from lightgbm import LGBMRegressor
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline

from core import PRODUCTS
from fetch import DATA, TZ, efa_day, load

warnings.filterwarnings("ignore")
RES = Path(__file__).resolve().parent / "results"
FIRST = "2024-10-01"                         # first predicted month (12 months of history before it)
LGB = dict(n_estimators=350, learning_rate=.03, num_leaves=15, min_child_samples=40, subsample=.8, subsample_freq=1,
           colsample_bytree=.8, verbose=-1, n_jobs=1, random_state=0)


# ---------------------------------------------------------------- hourly frame
def hourly() -> pd.DataFrame:
    """One row per delivery hour with everything public at 09:00 UK on D-1."""
    df = load("fc").merge(load("da"), on="t", how="outer").sort_values("t")
    df["day"] = efa_day(df.t)
    loc = df.t.dt.tz_convert(TZ)
    df["h"] = loc.dt.hour
    df["dow"] = df.day.dt.dayofweek
    df["month"] = df.day.dt.month
    df = df.drop_duplicates(["day", "h"])
    df[["wind_fc", "demand_fc"]] = df[["wind_fc", "demand_fc"]].interpolate(limit=6)
    df["resid"] = df.demand_fc - df.wind_fc
    d = df.groupby("day")
    for c in ("resid", "wind_fc", "demand_fc"):
        df[c + "_dm"] = d[c].transform("mean")
        df[c + "_dev"] = df[c] - df[c + "_dm"]
    df["resid_max"], df["resid_min"] = d.resid.transform("max"), d.resid.transform("min")
    df["resid_ramp"] = df.resid - df.resid.shift(1)
    piv = df.pivot(index="day", columns="h", values="da")
    resid = df.pivot(index="day", columns="h", values="resid")
    def back(p, k):
        s = p.copy()
        s.index = s.index + pd.Timedelta(days=k)
        return s.stack().rename("x").reindex(pd.MultiIndex.from_frame(df[["day", "h"]])).values
    for k in (1, 2, 7):
        df[f"da_l{k}"] = back(piv, k)                     # D-1 prices were published on D-2
        df[f"resid_l{k}"] = back(resid, k)
    m7 = piv.rolling(7, min_periods=4).mean()
    df["da_m7"] = back(m7, 1)
    dm = piv.mean(axis=1)
    df["dm_l1"] = df.day.map(dm.shift(1, freq="D"))
    df["dm_m7"] = df.day.map(dm.rolling(7, min_periods=4).mean().shift(1, freq="D"))
    rm = resid.mean(axis=1)
    df["resid_m7"] = df.day.map(rm.rolling(7, min_periods=4).mean().shift(1, freq="D"))
    g = load("gas").set_index("day").gas
    g = g.reindex(pd.date_range(g.index.min(), df.day.max())).ffill().shift(10)      # published weekly
    df["gas"] = df.day.map(g)
    return df.reset_index(drop=True)


DA_X = ["resid", "wind_fc", "demand_fc", "resid_dm", "resid_dev", "wind_fc_dm", "demand_fc_dev", "resid_max", "resid_min", "resid_ramp",
        "da_l1", "da_l2", "da_l7", "resid_l1", "resid_l7", "da_m7", "dm_l1", "dm_m7", "resid_m7", "gas", "h", "dow", "month"]


def months(df, first=None):
    return pd.date_range(first or FIRST, df.day.max(), freq="MS")


def day_ahead(df, first=None) -> pd.DataFrame:
    """Target is the price relative to the trailing 7-day mean level, so that a gas-driven change of level carries over.
    Average of gradient-boosted trees and a ridge regression per hour of day."""
    x = df.dropna(subset=["resid", "dm_m7", "da_l1", "da_m7"]).copy()
    x[DA_X] = x[DA_X].ffill()
    x["y"] = x.da - x.dm_m7
    lin = ["resid", "wind_fc", "demand_fc", "resid_max", "resid_min", "resid_l1", "resid_m7", "a1", "a7", "am", "gas", "we"]
    x["a1"], x["a7"], x["am"] = x.da_l1 - x.dm_m7, x.da_l7 - x.dm_m7, x.da_m7 - x.dm_m7
    x["we"] = (x.dow >= 5) * 1.0
    x[lin] = x[lin].ffill().bfill()
    def one(m):
        tr = x[(x.day < m) & x.da.notna() & (x.day >= m - pd.Timedelta(days=730))]
        te = x[(x.day >= m) & (x.day < m + pd.offsets.MonthBegin(1))].copy()
        if not len(te):
            return None
        w = np.exp(-(m - tr.day).dt.days / 240)
        gb = LGBMRegressor(objective="l1", **LGB).fit(tr[DA_X], tr.y, sample_weight=w)
        te["gb"] = gb.predict(te[DA_X])
        te["ri"] = np.nan
        for h, g in te.groupby("h"):
            th = tr[tr.h == h]
            r = make_pipeline(StandardScaler(), Ridge(30)).fit(th[lin], th.y.clip(-150, 250), ridge__sample_weight=w[th.index])
            te.loc[g.index, "ri"] = r.predict(g[lin])
        te["da_fc"] = te.dm_m7 + .5 * te.gb + .5 * te.ri
        te["da_gb"], te["da_ri"] = te.dm_m7 + te.gb, te.dm_m7 + te.ri
        return te[["t", "day", "h", "da", "da_fc", "da_gb", "da_ri", "da_l1", "da_l7", "da_m7"]]
    return pd.concat(Parallel(4)(delayed(one)(m) for m in months(x, first)))


ID_X = ["shape", "dev", "conv", "const"]


def intraday(df) -> pd.DataFrame:
    """Expected market index minus day-ahead for each half-hour, using day-ahead prices only (known by 14:00 on D-1).
    A four-term regression on the last 365 days: slope of the hourly curve inside the hour, distance from the day's mean,
    curvature against neighbouring hours, constant. A boosted-tree version had a higher error on validation and was dropped."""
    hr = df[["t", "day", "da"]].copy()
    full = load("da")                                       # includes the repeated hour on clock-change days
    hr = full.assign(day=efa_day(full.t)).sort_values("t")
    x = pd.concat([hr, hr.assign(t=hr.t + pd.Timedelta(minutes=30))]).sort_values("t").reset_index(drop=True)
    x = x.merge(load("mid")[["t", "mid"]], on="t", how="left")
    half = x.t.dt.minute == 30
    prev, nxt = x.da.shift(2), x.da.shift(-2)
    x["shape"] = (np.where(half, 1, -1) * (nxt - prev) / 8)
    x["conv"] = (nxt + prev) / 2 - x.da
    x[["shape", "conv"]] = x[["shape", "conv"]].fillna(0.0)
    x["dev"] = x.da - x.groupby("day").da.transform("mean")
    x["const"] = 1.0
    x["basis"] = x.mid - x.da
    x["sp"] = x.groupby("day").cumcount()
    out, coef = [], {}
    for m in months(x):
        tr = x[(x.day < m) & (x.day >= m - pd.Timedelta(days=365)) & x.basis.notna()]
        te = x[(x.day >= m) & (x.day < m + pd.offsets.MonthBegin(1))].copy()
        A, y = tr[ID_X].values, tr.basis.clip(-60, 60).values
        beta = np.linalg.solve(A.T @ A + np.eye(4), A.T @ y)
        te["basis_fc"] = te[ID_X].values @ beta
        coef[f"{m:%Y-%m}"] = dict(zip(ID_X, beta.round(4)))
        out.append(te[["t", "day", "sp", "da", "mid", "basis_fc"]])
    (DATA / "id_coef.json").write_text(json.dumps(coef))
    return pd.concat(out)


def carry(pred: pd.DataFrame):
    """How much of the latest intraday surprise persists: slope of the forecast error k half-hours ahead on the
    mean error of the last four published half-hours (published one hour behind). Fitted per month on earlier data."""
    e = (pred.mid - pred.da - pred.basis_fc).clip(-100, 100).reset_index(drop=True)
    recent = e.rolling(4).mean().shift(3)                 # index values up to t-3 are known when half-hour t is traded
    rho = {}
    for m in months(pred):
        k = (pred.day < m).values
        if k.sum() < 48 * 60:
            continue
        rho[f"{m:%Y-%m}"] = [round(float((recent[k] * e.shift(-j)[k]).sum() / ((recent[k] ** 2) * e.shift(-j)[k].notna()).sum()), 4)
                             for j in range(0, 50)]
    return rho


# ---------------------------------------------------------------- ancillary clearing prices
def eac_blocks() -> pd.DataFrame:
    """Price per product in each 4-hour block (£/MW/h). Reserve is bought per half-hour; a block price is the mean."""
    e = load("eac")
    e["day"] = efa_day(e.t)
    loc = e.t.dt.tz_convert(TZ)
    e["blk"] = ((loc.dt.hour + 1) % 24) // 4
    return e.groupby(["product", "day", "blk"]).agg(price=("price", "mean"), mw=("mw", "mean")).reset_index()


AN_X = ["l1", "l2", "l7", "m7", "m28", "blk", "dow", "month", "da_b", "da_hi", "da_lo", "da_dm", "wind_b", "resid_b", "sp_day"]


def ancillary(df, pred_da, first=None) -> pd.DataFrame:
    b = eac_blocks()
    hr = df[["t", "day", "h", "da", "wind_fc", "resid"]].merge(pred_da[["t", "da_fc"]], on="t", how="left")
    hr["blk"] = ((hr.h + 1) % 24) // 4
    feats = {}
    for tag, col in (("am", "da_fc"), ("pm", "da")):       # 09:00 uses the forecast price, 14:00 the auction result
        g = hr.assign(p=hr[col]).groupby(["day", "blk"]).agg(da_b=("p", "mean"), wind_b=("wind_fc", "mean"), resid_b=("resid", "mean"))
        d = hr.assign(p=hr[col]).groupby("day").p.agg(da_hi="max", da_lo="min", da_dm="mean")
        f = g.reset_index().merge(d.reset_index(), on="day")
        f["sp_day"] = f.da_hi - f.da_lo
        feats[tag] = f
    def one(prod):
        out = []
        s = b[b["product"] == prod]
        if len(s) < 60:
            return None
        p = s.pivot(index="day", columns="blk", values="price")
        idx = pd.date_range(p.index.min(), df.day.max())
        p = p.reindex(idx)
        if prod[1:] in ("QR", "BR", "SR"):
            p.loc[:s.day.max()] = p.loc[:s.day.max()].fillna(0.0)        # no purchase in a block clears nothing
        lag = {"l1": p.shift(1), "l2": p.shift(2), "l7": p.shift(7), "m7": p.shift(1).rolling(7, min_periods=3).mean(),
               "m28": p.shift(1).rolling(28, min_periods=7).mean()}
        x = pd.concat({k: v.stack(future_stack=True) for k, v in {**lag, "price": p}.items()}, axis=1).reset_index()
        x = x.rename(columns={x.columns[0]: "day", x.columns[1]: "blk"})
        x["dow"], x["month"], x["product"] = x.day.dt.dayofweek, x.day.dt.month, prod
        for tag in ("am", "pm"):
            z = x.merge(feats[tag], on=["day", "blk"], how="left")
            z["y"] = z.price - z.m7
            z["fc"] = np.nan
            for m in months(z, first):
                tr = z[(z.day < m) & z.y.notna() & z.da_b.notna()]
                k = (z.day >= m) & (z.day < m + pd.offsets.MonthBegin(1))
                if not k.any():
                    continue
                if len(tr) < 6 * 60:                                       # new product: persistence until 60 days exist
                    z.loc[k, "fc"] = z.loc[k, "m7"].fillna(0 if len(tr) == 0 else tr.price.mean())
                    continue
                w = np.exp(-(m - tr.day).dt.days / 180)
                q = tr.y.quantile([.01, .99])
                gb = LGBMRegressor(objective="l2", **{**LGB, "n_estimators": 150, "min_child_samples": 30}).fit(tr[AN_X], tr.y.clip(*q), sample_weight=w)
                z.loc[k, "fc"] = z.loc[k, "m7"] + gb.predict(z.loc[k, AN_X])
            z = z[z.day >= (first or FIRST)]
            out.append(z[["product", "day", "blk", "price", "fc", "l1", "m7"]].assign(stage=tag))
        return pd.concat(out)
    return pd.concat(Parallel(4)(delayed(one)(p) for p in PRODUCTS))


def scores(da, idp, an):
    def by(df, fn):
        return {k: fn(df[(df.day >= a) & (df.day <= z)]) for k, (a, z) in
                {"train": ("2024-10-01", "2025-06-30"), "validation": ("2025-07-01", "2025-12-31"), "test": ("2026-01-01", "2026-12-24")}.items()}
    d = da.dropna(subset=["da"])
    mae = lambda c: lambda x: round(float((x[c] - x.da).abs().mean()), 2)
    corr = lambda c: lambda x: round(float(x.groupby("day").apply(lambda g: g[c].corr(g.da, method="spearman")).mean()), 3)
    s = {"day_ahead_mae": {n: by(d, mae(c)) for n, c in (("model", "da_fc"), ("trees", "da_gb"), ("ridge", "da_ri"), ("yesterday", "da_l1"), ("last_week", "da_l7"))},
         "day_ahead_rank_corr": {n: by(d, corr(c)) for n, c in (("model", "da_fc"), ("yesterday", "da_l1"))}}
    i = idp.dropna(subset=["mid"])
    s["intraday_mae"] = {"model": by(i, lambda x: round(float((x.mid - x.da - x.basis_fc).abs().mean()), 2)),
                         "day_ahead_price": by(i, lambda x: round(float((x.mid - x.da).abs().mean()), 2))}
    a = an[(an.stage == "pm")].dropna(subset=["price", "fc", "m7", "l1"])
    s["ancillary_mae"] = {p: {"model": by(g, lambda x: round(float((x.fc - x.price).abs().mean()), 2) if len(x) else None),
                              "yesterday": by(g, lambda x: round(float((x.l1 - x.price).abs().mean()), 2) if len(x) else None)}
                          for p, g in a.groupby("product")}
    return s


def run(first=None):
    """first: refit only from this month (daily run); the published scores are then left unchanged."""
    df = hourly()
    da = day_ahead(df, first)
    idp = intraday(df)
    if (DATA / "pred_an.parquet").exists() and "--keep-ancillary" in sys.argv:
        an = pd.read_parquet(DATA / "pred_an.parquet")
    else:
        an = ancillary(df, da, first)
    da.to_parquet(DATA / "pred_da.parquet", index=False)
    idp.to_parquet(DATA / "pred_id.parquet", index=False)
    an.to_parquet(DATA / "pred_an.parquet", index=False)
    (DATA / "carry.json").write_text(json.dumps(carry(idp)))
    if first:
        return None
    s = scores(da, idp, an)
    (RES / "forecast_scores.json").write_text(json.dumps(s, indent=1))
    return s


if __name__ == "__main__":
    print(json.dumps(run(), indent=0))
