"""Variant I features: OUTAGE + SYSTEM TIGHTNESS only. No prices, no baseline, no price history.
Everything is known at the event's publishTime (REMIT fields, earlier REMIT revisions) or is a
day-ahead forecast for the half-hours being traded (wind/demand/margin forecasts, clock)."""
import numpy as np, pandas as pd
D = __import__("os").environ.get("REMIT_DATA", __import__("os").environ.get("REMIT_DATA", "/mnt/project-files/remit/data")) + "/"
FUELS = ["Fossil Gas", "Biomass", "Nuclear", "Fossil Hard coal", "Hydro Pumped Storage", "Wind Offshore"]  # rest -> Other
FEATURES = ["lost_mw", "frac_lost", "fuel_code", "is_consumption", "lag_h", "dur_log", "own_prior_lost",
            "out_unpl", "out_all", "out_unpl_rel", "out_all_rel", "margin_min", "margin_after", "nd_mean", "wind_rel", "sp_entry", "has_peak", "weekend"]

_hh = None; _rev = None
def hh():
    """Half-hourly day-ahead forecasts only. wind_rel = wind_fc minus its trailing 28-day mean, where the trailing
    mean ends 2 days before (only past forecasts are used)."""
    global _hh
    if _hh is None:
        h = pd.read_parquet(D + "hh_features.parquet", columns=["t", "wind_fc", "net_demand_fc", "margin_fc", "sp", "dow"]).set_index("t").sort_index()
        w = h.wind_fc.ffill()
        h["wind_norm"] = w.rolling(48 * 28, min_periods=48 * 7).mean().shift(96)
        h["wind_rel"] = h.wind_fc - h.wind_norm
        _hh = h
    return _hh

def revisions():
    global _rev
    if _rev is None:
        cols = ["mrid", "revisionNumber", "publishTime", "unavailabilityType", "eventStatus", "eventType", "lost_mw", "eventStartTime", "eventEndTime"]
        r = pd.read_parquet(D + "remit_all_revisions.parquet", columns=cols)
        r = r[r.publishTime.notna()].sort_values(["mrid", "publishTime", "revisionNumber"]).reset_index(drop=True)
        # a revision is "the latest for its mrid" from its publishTime until the next revision of that mrid is published
        r["valid_to"] = r.groupby("mrid").publishTime.shift(-1)
        _rev = r
    return _rev

def _sweep(r, T):
    """Sum of lost_mw over mrids whose LATEST revision published strictly before T is Active and whose
    event window covers T. Exact interval sweep: each revision contributes on [max(pub, start), min(valid_to, end))."""
    big = pd.Timestamp("2100-01-01", tz="UTC")
    a = np.maximum(r.publishTime.values, r.eventStartTime.fillna(r.publishTime).values)
    b = np.minimum(r.valid_to.fillna(big).values, r.eventEndTime.fillna(big).values)
    ok = b > a
    a, b, w = a[ok].astype("datetime64[ns]").astype(np.int64), b[ok].astype("datetime64[ns]").astype(np.int64), r.lost_mw.values[ok]
    times = np.concatenate([a, b]); vals = np.concatenate([w, -w])
    o = np.argsort(times, kind="stable"); times, cum = times[o], np.cumsum(vals[o])
    t = T.astype("datetime64[ns]").astype(np.int64)
    i = np.searchsorted(times, t, side="left")   # strictly before T (contribution starts at pub, so pub < T)
    return np.where(i > 0, cum[np.maximum(i - 1, 0)], 0.0)

def capacity_out(ev):
    r = revisions()
    r = r[(r.eventStatus == "Active") & (r.eventType == "Production unavailability") & (r.lost_mw > 0)]
    T = ev.publishTime.values
    out_all = _sweep(r, T); out_unpl = _sweep(r[r.unavailabilityType == "Unplanned"], T)
    # remove the event's own mrid (earlier revisions of the same message) -> reported separately as own_prior_lost
    rr = revisions()
    prior = pd.merge_asof(ev[["mrid", "publishTime"]].reset_index().sort_values("publishTime"),
                          rr[["mrid", "publishTime", "eventStatus", "lost_mw", "eventStartTime", "eventEndTime", "unavailabilityType", "eventType"]]
                          .rename(columns={"publishTime": "pt"}).sort_values("pt"),
                          left_on="publishTime", right_on="pt", by="mrid", allow_exact_matches=False).set_index("index").reindex(ev.reset_index().index)
    live = (prior.eventStatus == "Active") & (prior.eventStartTime.fillna(prior.pt) <= prior.publishTime) & \
           (prior.eventEndTime.isna() | (prior.eventEndTime > prior.publishTime)) & (prior.eventType == "Production unavailability")
    own = np.where(live, prior.lost_mw.fillna(0), 0.0)
    own_unpl = np.where(live & (prior.unavailabilityType == "Unplanned"), prior.lost_mw.fillna(0), 0.0)
    return out_all - own, out_unpl - own_unpl, own

_grid = None
def _out_normals():
    """Hourly capacity-out series (same de-duplicated latest-revision logic) and its trailing 30-day mean,
    lagged by 1 day, so 'relative to normal' uses only REMIT state published earlier."""
    global _grid
    if _grid is None:
        r = revisions()
        r = r[(r.eventStatus == "Active") & (r.eventType == "Production unavailability") & (r.lost_mw > 0)]
        g = pd.date_range(r.publishTime.min().floor("h"), pd.Timestamp.now(tz="UTC").ceil("h"), freq="h")
        a = pd.Series(_sweep(r, g.values), index=g); u = pd.Series(_sweep(r[r.unavailabilityType == "Unplanned"], g.values), index=g)
        _grid = pd.DataFrame({"all": a.rolling(24 * 30, min_periods=24 * 7).mean().shift(24),
                              "unpl": u.rolling(24 * 30, min_periods=24 * 7).mean().shift(24)})
    return _grid

def event_features(ev, horizon_h=6.0):
    h = hh(); e = ev.copy().reset_index(drop=True)
    entry = (e.publishTime + pd.Timedelta("15min")).dt.ceil("30min")
    end = pd.concat([entry + pd.Timedelta(hours=horizon_h), e.eventEndTime.fillna(entry + pd.Timedelta("12h"))], axis=1).min(axis=1)
    i0 = h.index.searchsorted(entry); i1 = h.index.searchsorted(end)
    n = np.maximum(i1 - i0, 0)
    mg, nd, wr, sp, dow = (h[c].values for c in ["margin_fc", "net_demand_fc", "wind_rel", "sp", "dow"])
    pk = (sp >= 32) & (sp <= 38); cpk = np.concatenate([[0], np.cumsum(pk)])
    mmin = np.full(len(e), np.nan); ndm = np.full(len(e), np.nan); wrm = np.full(len(e), np.nan)
    with np.errstate(all="ignore"):
        import warnings; warnings.simplefilter("ignore")
        for k in np.where(n > 0)[0]:
            a, b = i0[k], i1[k]
            mmin[k] = np.nanmin(mg[a:b]); ndm[k] = np.nanmean(nd[a:b]); wrm[k] = np.nanmean(wr[a:b])
    j = np.minimum(i0, len(h) - 1)
    e["n_hh"] = n
    e["frac_lost"] = (e.lost_mw / e.normalCapacity.where(e.normalCapacity > 0)).clip(0, 1)
    e["fuel_code"] = e.fuelType.map({f: i for i, f in enumerate(FUELS)}).fillna(len(FUELS)).astype(int)
    e["is_consumption"] = (e.eventType == "Consumption unavailability").astype(int)
    e["lag_h"] = (e.publish_lag_min / 60).clip(-24, 24)
    e["dur_log"] = np.log1p(e.duration_h.clip(0, 24 * 60))
    out_all, out_unpl, own = capacity_out(e)
    e["out_all"], e["out_unpl"], e["own_prior_lost"] = out_all, out_unpl, own
    gn = _out_normals(); k = gn.index.searchsorted(e.publishTime, side="right") - 1
    k = np.clip(k, 0, len(gn) - 1)
    e["out_all_rel"] = out_all - gn["all"].values[k]; e["out_unpl_rel"] = out_unpl - gn["unpl"].values[k]
    e["margin_min"] = mmin; e["margin_after"] = mmin - (e.lost_mw - own)
    e["nd_mean"] = ndm; e["wind_rel"] = wrm
    e["sp_entry"] = np.where(n > 0, sp[j], np.nan)
    e["has_peak"] = ((cpk[i1] - cpk[i0]) > 0).astype(int)
    e["weekend"] = np.where(n > 0, dow[j] >= 5, False).astype(int)
    e["lag_ok"] = e.publish_lag_min.abs() <= 1440
    return e
