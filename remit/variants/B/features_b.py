"""Variant B feature builder (leakage-safe). Used by model.py and make_trades."""
import numpy as np, pandas as pd
D = __import__("os").environ.get("REMIT_DATA", __import__("os").environ.get("REMIT_DATA", "/mnt/project-files/remit/data")) + "/"
DA_COLS = ["margin_fc", "net_demand_fc", "wind_fc", "demand_fc", "baseline", "p_same_sp7", "p_avg7", "p_avg30"]
_cache = {}

def load_hh():
    if "hh" not in _cache:
        h = pd.read_parquet(D + "hh_features.parquet", columns=["t", "sp"] + DA_COLS).set_index("t").sort_index()
        _cache["hh"] = h
    return _cache["hh"]

def load_rev():
    if "rev" not in _cache:
        r = pd.read_parquet(D + "remit_all_revisions.parquet", columns=["mrid", "revisionNumber", "publishTime", "unavailabilityType",
                                                                       "eventStatus", "eventType", "eventStartTime", "eventEndTime", "lost_mw"])
        r = r[r.publishTime.notna() & r.eventStartTime.notna() & r.eventEndTime.notna()]
        r = r.sort_values(["mrid", "publishTime", "revisionNumber"])
        r["next_pub"] = r.groupby("mrid").publishTime.shift(-1)
        r["next_pub"] = r.next_pub.fillna(pd.Timestamp("2100-01-01", tz="UTC"))
        mw = r.lost_mw.fillna(0).where(r.eventStatus != "Dismissed", 0.0)
        r["mw"] = mw.where(r.eventType == "Production unavailability", 0.0)
        r = r[r.mw > 0]
        r["unpl"] = (r.unavailabilityType == "Unplanned").astype(float)
        _cache["rev"] = r
    return _cache["rev"]

def entry_times(ev):
    return (ev.publishTime + pd.Timedelta("15min")).dt.ceil("30min")

def window_means(ev, horizon_h):
    """mean of day-ahead features over the half-hours a long trade would hold (entry .. min(entry+H, eventEnd))."""
    hh = load_hh()
    entry = entry_times(ev)
    end = pd.concat([entry + pd.Timedelta(hours=horizon_h), ev.eventEndTime.fillna(entry + pd.Timedelta("12h"))], axis=1).min(axis=1)
    hix = hh.index.values.astype("datetime64[ns]")
    i0 = np.searchsorted(hix, entry.values.astype("datetime64[ns]")); i1 = np.searchsorted(hix, end.values.astype("datetime64[ns]"))
    out = {}
    k = (i1 - i0).astype(float); k[k <= 0] = np.nan
    for c in DA_COLS:
        v = hh[c].ffill().fillna(0).values
        cs = np.concatenate([[0.0], np.cumsum(v)])
        out["w_" + c] = (cs[np.maximum(i1, i0)] - cs[i0]) / k
    sp0 = hh.sp.values[np.minimum(i0, len(hh) - 1)].astype(float)
    out["entry_sp"] = sp0
    out["n_hh"] = k
    return pd.DataFrame(out, index=ev.index)

def capacity_out(ev):
    """MW already known to be out (other mrids) at the event's entry half-hour, using only revisions published before the event."""
    r = load_rev()
    entry = entry_times(ev)
    P = ev.publishTime.values; T = entry.values
    unpl = np.zeros(len(ev)); plan = np.zeros(len(ev))
    rp = r.publishTime.values; rn = r.next_pub.values; rs = r.eventStartTime.values; re_ = r.eventEndTime.values
    rmw = r.mw.values; ru = r.unpl.values
    codes, _ = pd.factorize(pd.concat([r.mrid.astype(object), ev.mrid.astype(object)]))
    rid = codes[:len(r)]; me = codes[len(r):]
    mon = ev.publishTime.dt.strftime("%Y-%m").values
    for m in np.unique(mon):
        ix = np.where(mon == m)[0]
        pmin, pmax, tmin, tmax = P[ix].min(), P[ix].max(), T[ix].min(), T[ix].max()
        c = np.where((rp < pmax) & (rn > pmin) & (re_ > tmin) & (rs <= tmax))[0]
        if len(c) == 0: continue
        for s in range(0, len(ix), 400):
            j = ix[s:s + 400]
            mask = (rp[c][None, :] < P[j][:, None]) & (rn[c][None, :] >= P[j][:, None]) & \
                   (rs[c][None, :] <= T[j][:, None]) & (re_[c][None, :] > T[j][:, None]) & (rid[c][None, :] != me[j][:, None])
            w = mask * rmw[c][None, :]
            unpl[j] = (w * ru[c][None, :]).sum(1); plan[j] = (w * (1 - ru[c][None, :])).sum(1)
    return pd.DataFrame({"capout_unpl": unpl, "capout_plan": plan}, index=ev.index)

def recent_events(ev, all_ev):
    """count and MW of other unplanned events first published in the 24h before this one."""
    a = all_ev.sort_values("publishTime"); pt = a.publishTime.values.astype("datetime64[ns]"); cs = np.concatenate([[0.0], np.cumsum(a.lost_mw.fillna(0).values)])
    P = ev.publishTime.values.astype("datetime64[ns]")
    i1 = np.searchsorted(pt, P, side="left"); i0 = np.searchsorted(pt, P - np.timedelta64(24, "h"), side="left")
    return pd.DataFrame({"n_ev_24h": (i1 - i0).astype(float), "mw_ev_24h": cs[i1] - cs[i0]}, index=ev.index)

FUELS = ["Fossil Gas", "Biomass", "Other", "Hydro Pumped Storage", "Wind Offshore", "Fossil Hard coal", "Nuclear", "Wind Onshore", "Fossil Oil"]
FEATS = ["lost_mw", "normalCapacity", "lost_frac", "fuel", "consumption", "duration_h", "publish_lag_min", "pub_hour", "pub_dow",
         "w_margin_fc", "w_net_demand_fc", "w_wind_fc", "w_demand_fc", "w_baseline", "w_p_same_sp7", "w_p_avg7", "w_p_avg30",
         "entry_sp", "n_hh", "lost_over_margin", "capout_unpl", "capout_plan", "n_ev_24h", "mw_ev_24h"]

def build(ev, horizon_h, all_ev=None):
    ev = ev.copy()
    if all_ev is None: all_ev = ev
    f = pd.DataFrame(index=ev.index)
    f["lost_mw"] = ev.lost_mw.fillna(0); f["normalCapacity"] = ev.normalCapacity
    f["lost_frac"] = f.lost_mw / ev.normalCapacity.replace(0, np.nan)
    f["fuel"] = pd.Categorical(ev.fuelType.where(ev.fuelType.isin(FUELS), "Unknown"), categories=FUELS + ["Unknown"]).codes
    f["consumption"] = (ev.eventType == "Consumption unavailability").astype(float)
    f["duration_h"] = ev.duration_h.clip(-48, 2000); f["publish_lag_min"] = ev.publish_lag_min.clip(-1440, 1440)
    lt = ev.publishTime.dt.tz_convert("Europe/London")
    f["pub_hour"] = lt.dt.hour + lt.dt.minute / 60; f["pub_dow"] = lt.dt.dayofweek
    f = f.join(window_means(ev, horizon_h))
    f["lost_over_margin"] = f.lost_mw / f.w_margin_fc.clip(lower=500)
    f = f.join(capacity_out(ev)).join(recent_events(ev, all_ev))
    return f[FEATS]
