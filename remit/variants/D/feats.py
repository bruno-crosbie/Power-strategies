"""Variant D feature builder: event REMIT fields at publish time + day-ahead tightness of the traded half-hours
+ system unavailability already known (from REMIT revisions published strictly before the event)."""
import numpy as np, pandas as pd
D = __import__("os").environ.get("REMIT_DATA", __import__("os").environ.get("REMIT_DATA", "/mnt/project-files/remit/data")) + "/"
DA_COLS = ["wind_fc", "demand_fc", "net_demand_fc", "margin_fc", "p_avg7", "p_avg30", "p_same_sp7", "baseline"]
FUELS = ["Fossil Gas", "Biomass", "Other", "Hydro Pumped Storage", "Wind Offshore", "Fossil Hard coal", "Nuclear"]
ETYPES = ["Production unavailability", "Consumption unavailability", "Transmission unavailability"]
_cache = {}


def _hh():
    if "hh" not in _cache:
        h = pd.read_parquet(D + "hh_features.parquet", columns=["t"] + DA_COLS + ["sp", "dow", "month"])
        _cache["hh"] = h.set_index("t").sort_index()
    return _cache["hh"]


def _outage_grid():
    """MW unavailable per 30-min grid point, using only revisions published before that point."""
    if "out" in _cache:
        return _cache["out"]
    r = pd.read_parquet(D + "remit_all_revisions.parquet",
                        columns=["mrid", "publishTime", "eventStartTime", "eventEndTime", "eventStatus", "lost_mw", "unavailabilityType"])
    r = r.dropna(subset=["publishTime", "eventStartTime", "eventEndTime"]).sort_values(["mrid", "publishTime"])
    nxt = r.groupby("mrid").publishTime.shift(-1)
    r["a"] = np.maximum(r.publishTime, r.eventStartTime)
    r["b"] = r.eventEndTime.where(nxt.isna(), np.minimum(r.eventEndTime, nxt.fillna(r.eventEndTime)))
    r = r[(r.eventStatus.fillna("Active") != "Inactive") & (r.lost_mw > 0) & (r.b > r.a)]
    grid = pd.date_range("2020-12-01", "2027-01-01", freq="30min", tz="UTC")
    out = {}
    for name, rr in {"all": r, "unpl": r[r.unavailabilityType == "Unplanned"]}.items():
        d = np.zeros(len(grid) + 1)
        ia = grid.searchsorted(rr.a.dt.ceil("30min")); ib = grid.searchsorted(rr.b.dt.ceil("30min"))
        np.add.at(d, ia, rr.lost_mw.values); np.add.at(d, ib, -rr.lost_mw.values)
        out[name] = pd.Series(np.cumsum(d)[:-1], index=grid)
    _cache["out"] = out
    return out


def entry_window(ev, horizon_h):
    entry = (ev.publishTime + pd.Timedelta("15min")).dt.ceil("30min")
    end = pd.concat([entry + pd.Timedelta(hours=horizon_h), ev.eventEndTime.fillna(entry + pd.Timedelta("12h"))], axis=1).min(axis=1)
    return entry, end


def build(ev, horizon_h=6.0):
    ev = ev.copy()
    X = pd.DataFrame(index=ev.index)
    X["lost_mw"] = ev.lost_mw.fillna(0)
    X["normal_mw"] = ev.normalCapacity
    X["frac_lost"] = (ev.lost_mw / ev.normalCapacity.replace(0, np.nan)).clip(0, 1)
    X["lag_min"] = ev.publish_lag_min.clip(-1440, 1440)
    X["start_ahead_h"] = ((ev.eventStartTime - ev.publishTime).dt.total_seconds() / 3600).clip(-48, 48)
    X["dur_h"] = ((ev.eventEndTime - ev.publishTime).dt.total_seconds() / 3600).clip(-24, 24 * 30)
    X["log_dur_left"] = np.log1p(X.dur_h.clip(lower=0))
    for f in FUELS:
        X["fuel_" + f.split()[-1].lower()] = (ev.fuelType == f).astype(float)
    for et in ETYPES:
        X["et_" + et.split()[0].lower()] = (ev.eventType == et).astype(float)
    c = ev.cause.fillna("").str.lower()
    X["cause_trip"] = c.str.contains("trip|fault|fail|break|leak").astype(float)
    X["cause_plan"] = c.str.contains("plan|available|closed|full capacity|state of charge").astype(float)
    lp = ev.publishTime.dt.tz_convert("Europe/London")
    X["pub_hour"] = lp.dt.hour + lp.dt.minute / 60

    # concurrency: other events published in the preceding hours (publishTime strictly earlier)
    pt = ev.publishTime.values.astype("datetime64[ns]").astype(np.int64)
    o = np.argsort(pt); pts = pt[o]; lm = X.lost_mw.values[o]; cs = np.concatenate([[0], np.cumsum(lm)])
    for h in (1, 6):
        lo = np.searchsorted(pts, pts - h * 3600 * 10**9, "left"); hi = np.searchsorted(pts, pts, "left")
        v = np.empty(len(pt)); v[o] = cs[hi] - cs[lo]
        X[f"recent_lost_{h}h"] = v

    # system MW unavailable known before publish
    out = _outage_grid()
    q = (ev.publishTime - pd.Timedelta("1s")).dt.floor("30min")
    for k, s in out.items():
        X[f"out_{k}_now"] = s.reindex(q).values
        X[f"out_{k}_chg24"] = X[f"out_{k}_now"] - s.reindex(q - pd.Timedelta("24h")).values

    # day-ahead features averaged over the traded half-hours
    hh = _hh()
    entry, end = entry_window(ev, horizon_h)
    i0 = hh.index.searchsorted(entry); i1 = np.maximum(hh.index.searchsorted(end), i0 + 1)
    for col in DA_COLS + ["sp"]:
        v = hh[col].values.astype(float); ok = ~np.isnan(v)
        csv = np.concatenate([[0], np.cumsum(np.where(ok, v, 0))]); csn = np.concatenate([[0], np.cumsum(ok)])
        i0c = np.clip(i0, 0, len(v)); i1c = np.clip(i1, 0, len(v))
        n = csn[i1c] - csn[i0c]
        X["da_" + col] = np.where(n > 0, (csv[i1c] - csv[i0c]) / np.maximum(n, 1), np.nan)
    X["da_min_margin"] = X.da_margin_fc  # margin is daily -> mean is fine
    X["n_hh"] = (i1 - i0).astype(float)
    X["da_dow"] = hh.dow.reindex(entry).values
    X["base_rel"] = X.da_baseline / X.da_p_avg30
    X["same_minus_base"] = X.da_p_same_sp7 - X.da_baseline
    X["lost_over_margin"] = X.lost_mw / X.da_margin_fc.clip(lower=200)
    X["out_over_margin"] = X.out_unpl_now / X.da_margin_fc.clip(lower=200)
    X.drop(columns=["da_min_margin"], inplace=True)
    return X
