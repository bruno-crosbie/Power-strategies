"""Variant A feature builder: interpretable per-event features (REMIT fields at publish + day-ahead features of held half-hours)."""
import numpy as np, pandas as pd
D = __import__("os").environ.get("REMIT_DATA", __import__("os").environ.get("REMIT_DATA", "/mnt/project-files/remit/data")) + "/"
_HH = None

def load_hh():
    global _HH
    if _HH is None:
        # never load mid/ssp/niv/baseline here: only day-ahead features
        h = pd.read_parquet(D + "hh_features.parquet", columns=["t", "date", "wind_fc", "demand_fc", "net_demand_fc", "margin_fc", "sp", "dow", "p_avg30"])
        h = h.sort_values("t").reset_index(drop=True)
        # 'normal' level of net demand / margin: 30-day mean of daily forecasts, lagged 2 days (known at D-1 09:00)
        daily = h.groupby("date")[["net_demand_fc", "margin_fc"]].mean()
        roll = daily.shift(2).rolling(30, min_periods=10).mean()
        h["nd30"] = h.date.map(roll.net_demand_fc); h["mg30"] = h.date.map(roll.margin_fc)
        h["peak"] = ((h.sp >= 32) & (h.sp <= 39) & (h.dow < 5)).astype(float)  # 16:00-20:00 local weekdays
        _HH = h.set_index("t")
    return _HH

def build(events, horizon_h=6.0):
    """events: DataFrame like events.parquet. Returns per-event feature frame indexed by mrid."""
    h = load_hh()
    e = events[events.publishTime.notna()].copy()
    if "mrid" in e.columns: e = e.set_index("mrid")
    entry = (e.publishTime + pd.Timedelta("15min")).dt.ceil("30min")
    end = pd.concat([entry + pd.Timedelta(hours=horizon_h), e.eventEndTime.fillna(entry + pd.Timedelta("12h"))], axis=1).min(axis=1)
    i0 = h.index.searchsorted(entry); i1 = h.index.searchsorted(end)
    cols = ["net_demand_fc", "margin_fc", "nd30", "mg30", "peak", "p_avg30"]
    cs = {c: np.concatenate([[0.0], np.nan_to_num(h[c].values).cumsum()]) for c in cols}
    cnt = {c: np.concatenate([[0], h[c].notna().values.cumsum()]) for c in cols}
    out = pd.DataFrame(index=e.index)
    for c in cols:
        n = cnt[c][i1] - cnt[c][i0]
        out[c] = np.where(n > 0, (cs[c][i1] - cs[c][i0]) / np.maximum(n, 1), np.nan)
    out["n_hh"] = i1 - i0
    out["lost_gw"] = e.lost_mw.clip(0, 2000) / 1000.0
    # tightness: net demand above its recent norm and margin below its recent norm, both in GW
    out["nd_rel"] = (out.net_demand_fc - out.nd30) / 1000.0
    out["mg_rel"] = (out.margin_fc - out.mg30) / 1000.0
    out["publish_lag_min"] = e.publish_lag_min
    out["eventStartTime"] = e.eventStartTime; out["publishTime"] = e.publishTime
    out["eventType"] = e.eventType; out["fuelType"] = e.fuelType
    return out
