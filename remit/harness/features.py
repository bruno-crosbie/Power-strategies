"""Leakage-safe day-ahead features: for each half-hour t, use only forecasts published before
the cutoff = 09:00 UTC on the day before delivery (roughly when the day-ahead auction closes)."""
import numpy as np, pandas as pd
D = __import__("os").environ.get("REMIT_DATA", __import__("os").environ.get("REMIT_DATA", "/mnt/project-files/remit/data")) + "/"

def asof_dayahead(fc, value, key="startTime"):
    fc = fc.copy()
    fc["t"] = pd.to_datetime(fc[key], utc=True); fc["pub"] = pd.to_datetime(fc.publishTime, utc=True)
    cutoff = (fc.t.dt.tz_convert("Europe/London").dt.normalize() - pd.Timedelta("1D")).dt.tz_convert("UTC") + pd.Timedelta("9h")
    fc = fc[fc.pub <= cutoff].sort_values("pub")
    return fc.groupby("t")[value].last()

def build_hh():
    hh = pd.read_parquet(D + "hh.parquet")[["t", "mid", "mid_vol", "ssp", "niv"]]
    w = asof_dayahead(pd.read_parquet(D + "forecasts/windfor.parquet"), "generation")
    w = w.reindex(pd.date_range(w.index.min(), w.index.max(), freq="30min")).interpolate(limit=4)  # hourly -> half-hourly
    nd = asof_dayahead(pd.read_parquet(D + "forecasts/ndf.parquet"), "demand")
    oc = pd.read_parquet(D + "forecasts/ocnmfd.parquet")
    oc["pub"] = pd.to_datetime(oc.publishTime, utc=True); oc["d"] = pd.to_datetime(oc.forecastDate)
    hh["wind_fc"] = hh.t.map(w); hh["demand_fc"] = hh.t.map(nd)
    lt = hh.t.dt.tz_convert("Europe/London")
    hh["date"] = lt.dt.tz_localize(None).dt.normalize()
    cut = (lt.dt.normalize() - pd.Timedelta("1D")).dt.tz_convert("UTC") + pd.Timedelta("9h")
    oc = oc.sort_values("pub")
    # margin (surplus) for delivery date, latest published before D-1 09:00 UTC
    o2 = pd.merge_asof(hh[["t", "date"]].assign(cut=cut).sort_values("cut"), oc.rename(columns={"d": "date"})[["date", "pub", "surplus"]].sort_values("pub"),
                       left_on="cut", right_on="pub", by="date", direction="backward")
    hh = hh.merge(o2[["t", "surplus"]], on="t", how="left").rename(columns={"surplus": "margin_fc"})
    hh["sp"] = lt.dt.hour * 2 + lt.dt.minute // 30
    hh["dow"] = lt.dt.dayofweek; hh["month"] = lt.dt.month
    hh["net_demand_fc"] = hh.demand_fc - hh.wind_fc
    # price history known at D-1 09:00: prices up to end of D-2
    hh = hh.sort_values("t").reset_index(drop=True)
    daily = hh.groupby("date").mid.mean()
    hh["p_avg7"] = hh.date.map(daily.shift(2).rolling(7, min_periods=3).mean())
    hh["p_avg30"] = hh.date.map(daily.shift(2).rolling(30, min_periods=10).mean())
    same = hh.pivot_table(index="date", columns="sp", values="mid")
    same7 = same.shift(2).rolling(7, min_periods=3).mean().stack().rename("p_same_sp7").reset_index()
    hh = hh.merge(same7, on=["date", "sp"], how="left")
    return hh
