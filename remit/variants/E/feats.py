import sys, numpy as np, pandas as pd
sys.path.insert(0, __import__("os").environ.get("REMIT_HOME", "/home/user/remit") + "/harness")
D = __import__("os").environ.get("REMIT_DATA", __import__("os").environ.get("REMIT_DATA", "/mnt/project-files/remit/data")) + "/"
PEAK = (32, 38)      # local 16:00-19:30
DAY = (14, 39)       # local 07:00-19:30
_hh = None
def hh():
    global _hh
    if _hh is None:
        _hh = pd.read_parquet(D + "hh_features.parquet", columns=["t", "margin_fc", "net_demand_fc", "sp", "dow"]).set_index("t").sort_index()
    return _hh

def event_features(ev, horizon_h=6.0):
    """Features of the half-hours a long trade would hold. Uses only REMIT fields at publish
    and day-ahead forecast columns (no prices/outcomes)."""
    h = hh(); e = ev.copy()
    entry = (e.publishTime + pd.Timedelta("15min")).dt.ceil("30min")
    end = pd.concat([entry + pd.Timedelta(hours=horizon_h), e.eventEndTime.fillna(entry + pd.Timedelta("12h"))], axis=1).min(axis=1)
    i0 = h.index.searchsorted(entry); i1 = h.index.searchsorted(end)
    sp = h.sp.values; dow = h.dow.values; mg = h.margin_fc.values; nd = h.net_demand_fc.values
    pk = (sp >= PEAK[0]) & (sp <= PEAK[1]); wd = (dow < 5) & (sp >= DAY[0]) & (sp <= DAY[1])
    cpk = np.concatenate([[0], np.cumsum(pk)]); cwd = np.concatenate([[0], np.cumsum(wd)])
    n = np.maximum(i1 - i0, 0)
    mmin = np.full(len(e), np.nan); ndmax = np.full(len(e), np.nan)
    for k in np.where(n > 0)[0]:
        a, b = i0[k], i1[k]
        with np.errstate(all="ignore"):
            mmin[k] = np.nanmin(mg[a:b]) if np.isfinite(mg[a:b]).any() else np.nan
            ndmax[k] = np.nanmax(nd[a:b]) if np.isfinite(nd[a:b]).any() else np.nan
    e["n_hh"] = n
    e["has_peak"] = (cpk[i1] - cpk[i0]) > 0
    e["has_wkday"] = (cwd[i1] - cwd[i0]) > 0
    e["margin_min"] = mmin; e["nd_max"] = ndmax
    e["lag_ok"] = e.publish_lag_min.abs() <= 1440
    return e
