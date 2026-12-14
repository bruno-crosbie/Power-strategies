"""Variant H features: outage size + day-ahead system tightness + time of day over the half-hours held.
Only REMIT fields at publish time and day-ahead forecast columns are used (no prices, no baseline)."""
import numpy as np, pandas as pd
D = __import__("os").environ.get("REMIT_DATA", __import__("os").environ.get("REMIT_DATA", "/mnt/project-files/remit/data")) + "/"
PEAK = (32, 38)      # local SP 32-38 = 16:00-19:30
_hh = None
def hh():
    global _hh
    if _hh is None:
        _hh = pd.read_parquet(D + "hh_features.parquet", columns=["t", "margin_fc", "net_demand_fc", "sp", "dow"]).set_index("t").sort_index()
    return _hh

def event_features(ev, horizon_h=6.0):
    h = hh(); e = ev.reset_index(drop=("mrid" in ev.columns)).copy()
    entry = (e.publishTime + pd.Timedelta("15min")).dt.ceil("30min")
    end = pd.concat([entry + pd.Timedelta(hours=horizon_h), e.eventEndTime.fillna(entry + pd.Timedelta("12h"))], axis=1).min(axis=1)
    i0 = h.index.searchsorted(entry); i1 = h.index.searchsorted(end)
    sp = h.sp.values; mg = h.margin_fc.values; nd = h.net_demand_fc.values
    pk = (sp >= PEAK[0]) & (sp <= PEAK[1]); cpk = np.concatenate([[0], np.cumsum(pk)])
    n = np.maximum(i1 - i0, 0)
    mmin = np.full(len(e), np.nan); ndmax = np.full(len(e), np.nan); ndmean = np.full(len(e), np.nan)
    for k in np.where(n > 0)[0]:
        a, b = i0[k], i1[k]
        m, d = mg[a:b], nd[a:b]
        if np.isfinite(m).any(): mmin[k] = np.nanmin(m)
        if np.isfinite(d).any(): ndmax[k] = np.nanmax(d); ndmean[k] = np.nanmean(d)
    e["n_hh"] = n
    e["frac_peak"] = np.where(n > 0, (cpk[np.minimum(i1, len(pk))] - cpk[np.minimum(i0, len(pk))]) / np.maximum(n, 1), 0.0)
    e["has_peak"] = e.frac_peak > 0
    e["margin_min"] = mmin; e["nd_max"] = ndmax; e["nd_mean"] = ndmean
    e["lost_mw"] = e.lost_mw.fillna(0).clip(lower=0)
    e["lost_over_margin"] = e.lost_mw / np.maximum(e.margin_min, 500)   # shock relative to day-ahead headroom
    e["entry_sp"] = entry.dt.tz_convert("Europe/London").dt.hour * 2 + entry.dt.tz_convert("Europe/London").dt.minute // 30
    e["lag_ok"] = e.publish_lag_min.abs() <= 1440
    e["supply"] = e.eventType != "Consumption unavailability"
    return e
