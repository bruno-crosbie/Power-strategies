"""One hourly table with every input as it was known at each decision. Times UTC, naive. Writes MEGA_DATA/{new,old}.parquet.

  python table.py new | old

Weather engine and stack forecasts are read from MEGA_DATA/weather (history2_*.parquet) and MEGA_DATA/stack.parquet, outage notices
from MEGA_DATA/remit.parquet. They are optional: a missing file gives empty columns.
"""
import os, sys
os.environ.setdefault("DESK_UNLOCK", "lead")
import numpy as np, pandas as pd
import auction as S
from fetch import DATA

H1, MIN = pd.Timedelta(hours=1), pd.Timedelta(minutes=1)


def cuts(H):
    a = (pd.DatetimeIndex(H.dd) - pd.Timedelta(days=1) + pd.Timedelta(hours=9, minutes=15)).tz_localize(S.UK).tz_convert("UTC").tz_localize(None)
    return a, H.index - 510 * MIN, H.index - 90 * MIN


def weather(H):
    """Engine minus operator, GW. The noon forecast is always public 8.5 h before an hour of the next delivery day (from 14:30 the day before)."""
    for tag, f in (("A", "auction"), ("B", "noon"), ("C", "2h")):
        p = f"{DATA}/weather/history2_{f}.parquet"
        if os.path.exists(p):
            w = pd.read_parquet(p)
            w.index = pd.DatetimeIndex(w.index).tz_convert("UTC").tz_localize(None)
            w = w[~w.index.duplicated()].reindex(H.index)
            H["gr" + tag], H["gw" + tag] = (w.residual_p - w.residual_op) / 1e3, (w.wind_p - w.wind_op) / 1e3
            H["ms" + tag] = w.residual_miss / 1e3
    return H


def outages(H):
    """Unplanned capacity lost at each hour as stated at the revision time, less what was stated at the auction, GW."""
    p = f"{DATA}/remit.parquet"
    if not os.path.exists(p):
        return H
    r = pd.read_parquet(p, columns=["mrid", "revisionNumber", "publishTime", "eventType", "unavailabilityType", "eventStatus", "eventStartTime", "eventEndTime", "lost_mw", "assetId"])
    for c in ("publishTime", "eventStartTime", "eventEndTime"):
        r[c] = r[c].dt.tz_convert("UTC").dt.tz_localize(None).clip(pd.Timestamp("2000-01-01"), pd.Timestamp("2099-01-01")).astype("datetime64[ns]")   # a few notices carry the year 1
    r = r.sort_values(["mrid", "publishTime", "revisionNumber"])
    r["until"] = r.groupby("mrid").publishTime.shift(-1).fillna(pd.Timestamp("2100-01-01"))
    r = r[(r.eventType == "Production unavailability") & (r.unavailabilityType == "Unplanned") & (r.eventStatus == "Active") & (r.lost_mw >= 50)]
    t = H.index.to_numpy()
    cut = [np.asarray(c, "datetime64[ns]") for c in cuts(H)]
    out = np.zeros((3, len(H)))
    i0, i1 = np.searchsorted(t, r.eventStartTime.to_numpy() - np.timedelta64(30, "m")), np.searchsorted(t, r.eventEndTime.to_numpy() - np.timedelta64(30, "m"))
    for a, b, p0, p1, mw in zip(i0, i1, r.publishTime.to_numpy(), r.until.to_numpy(), r.lost_mw.to_numpy()):
        if b > a:
            for k in range(3):
                c = cut[k][a:b]
                out[k, a:b] += mw * ((c >= p0) & (c < p1))
    H["outA"], H["outB"], H["outC"] = out[0] / 1e3, (out[1] - out[0]) / 1e3, (out[2] - out[0]) / 1e3
    return H


def late(H, folder):
    """Inputs of the 90-minute revision. The last half-hour used started 150 minutes before the hour."""
    h = S._load(folder, "sip", None).set_index("t").join(S._load(folder, "mid", None).set_index("t"))
    h.loc[~(h.vol > 0), "mid"] = np.nan
    h = h.asfreq("30min")
    sp = h.sip - h.mid
    at = lambda s: s.reindex(H.index - 150 * MIN).to_numpy()
    H["nivC0"], H["nivC4"], H["nivC16"] = at(h.niv), at(h.niv.rolling(4, min_periods=2).mean()), at(h.niv.rolling(16, min_periods=8).mean())
    H["spC4"], H["spC16"] = at(sp.rolling(4, min_periods=2).mean()), at(sp.rolling(16, min_periods=8).mean())
    f = S._load(folder, "fuel", None).set_index("t").asfreq("30min")
    w = pd.Series(S._asof(S._load(folder, "wind", None), H.index, H.index - 150 * MIN), H.index)
    H["windC"] = w
    err = f.windo - w.reindex(f.index.floor("h")).to_numpy()
    H["werrC"] = at(err.rolling(4, min_periods=2).mean())
    return H


def finish(H):
    f = pd.read_parquet(f"{DATA}/final.parquet").sipf.resample("h").agg(["mean", "count"])
    n = S._load(f"{DATA}/{'old' if H.index[0].year < 2020 else 'new'}", "sip", None).set_index("t").niv
    H["niv0"], H["niv1"] = n.reindex(H.index), n.reindex(H.index + 30 * MIN).to_numpy()      # for own impact only, never an input
    H["sipf"] = f["mean"].where(f["count"] == 2).reindex(H.index).where(H.sip.notna())
    return H


def new():
    last = max(pd.read_parquet(f"{DATA}/new/{p}").t.max() for p in sorted(os.listdir(f"{DATA}/new")) if p.startswith("sip_"))
    H = S.table(f"{DATA}/new", (last - pd.Timedelta(hours=22, minutes=30)).normalize())
    H = late(outages(weather(H)), f"{DATA}/new")
    p = f"{DATA}/stack.parquet"
    if os.path.exists(p):
        H["stack"] = pd.read_parquet(p).stack_price.reindex(H.index)
    return finish(H)


def old(first="2016-09-01", last="2020-09-30"):
    """The same table for the older years: auction prices from Open Power System Data, demand forecast from old_inputs.py, no solar forecast."""
    d = f"{DATA}/old"
    idx = pd.date_range(first, pd.Timestamp(last) + 23 * H1, freq="h")
    L = lambda n: S._load(d, n, None)
    H = pd.DataFrame(index=idx)
    h = L("sip").set_index("t").join(L("mid").set_index("t"))
    h.loc[~(h.vol > 0), "mid"] = np.nan
    n, h = h.resample("h").count(), h.resample("h").mean()
    for c in ("sip", "mid", "niv"):
        H[c] = h[c].where(n[c] == 2).reindex(idx)
    H["da"] = pd.read_parquet(f"{DATA}/opsd/gb.parquet")["GB_GBN_price_day_ahead"].astype(float).reindex(idx)
    f = L("fuel").set_index("t").resample("h").mean()
    for c in f:
        H[c] = f[c].reindex(idx)
    loc = idx.tz_localize("UTC").tz_convert(S.UK)
    H["hr"], H["dd"] = loc.hour, (loc.tz_localize(None) + H1).normalize()
    H["pos"] = H.groupby("dd").cumcount()
    a, b, _ = cuts(H)
    wind = L("wind")
    H["wind"], H["windB"] = S._asof(wind, idx, a), S._asof(wind, idx, b)
    c, e = (pd.read_parquet(f"{DATA}/ext/{x}.parquet").v for x in ("ndf_card", "ndf_ent"))
    H["ndf"] = c.where(c.index >= "2018-01-02").combine_first(e[e.index < "2018-01-02"]).reindex(idx)
    H["ndfB"] = H.ndf
    for c in ("sol", "ewind", "solB", "imbB", "imbB4"):
        H[c] = 0.0
    return finish(late(H, d))


if __name__ == "__main__":
    T = {"new": new, "old": old}[sys.argv[1]]()
    T.to_parquet(f"{DATA}/table_{sys.argv[1]}.parquet")
    print(T.shape, T.index[0], T.index[-1])
    print(T.notna().groupby(T.index.year).mean().round(2).T.to_string())
