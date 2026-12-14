"""Build shared, leakage-safe base tables for all REMIT strategy variants.
events.parquet : one row per unplanned outage event (first published revision only)
hh.parquet     : half-hourly grid with prices and day-ahead forecasts as issued
"""
import glob, json
import numpy as np, pandas as pd
D = __import__("os").environ.get("REMIT_DATA", __import__("os").environ.get("REMIT_DATA", "/mnt/project-files/remit/data")) + "/"
r = pd.concat(pd.read_parquet(f) for f in sorted(glob.glob(D + "remit_raw/*.parquet")))
for c in ["publishTime", "eventStartTime", "eventEndTime"]:
    r[c] = pd.to_datetime(r[c], utc=True, errors="coerce")
r = r.drop_duplicates(["mrid", "revisionNumber"])
r["lost_mw"] = (r.normalCapacity - r.availableCapacity).clip(lower=0)
q = {"messages": len(r), "events_all": r.mrid.nunique()}
u = r[r.unavailabilityType == "Unplanned"].sort_values(["publishTime", "revisionNumber"])
first = u.groupby("mrid", as_index=False).first()
q["unplanned_events"] = len(first)
q["first_seen_rev_gt1"] = int((first.revisionNumber > 1).sum())
q["missing_capacity"] = int(first[["normalCapacity", "availableCapacity"]].isna().any(axis=1).sum())
first["publish_lag_min"] = (first.publishTime - first.eventStartTime).dt.total_seconds() / 60
first["duration_h"] = (first.eventEndTime - first.eventStartTime).dt.total_seconds() / 3600
first["year"] = first.publishTime.dt.year
ev = first[["mrid", "revisionNumber", "publishTime", "eventStartTime", "eventEndTime", "assetId", "affectedUnit",
            "participantId", "fuelType", "eventType", "normalCapacity", "availableCapacity", "lost_mw", "cause",
            "publish_lag_min", "duration_h", "year"]]
ev.to_parquet(D + "events.parquet", index=False)
# all revisions kept separately (needed later for "known outages at time t", must filter by publishTime)
r.drop(columns=["outageProfile"]).to_parquet(D + "remit_all_revisions.parquet", index=False)
# half-hourly grid
mid = pd.read_parquet(D + "prices/mid_apx.parquet"); mid["t"] = pd.to_datetime(mid.startTime, utc=True)
sp = pd.read_parquet(D + "prices/system_prices.parquet"); sp["t"] = pd.to_datetime(sp.startTime, utc=True)
sp = sp.drop_duplicates("t", keep="last")
hh = mid[["t", "price", "volume"]].rename(columns={"price": "mid", "volume": "mid_vol"}).merge(
    sp[["t", "systemSellPrice", "netImbalanceVolume"]].rename(columns={"systemSellPrice": "ssp", "netImbalanceVolume": "niv"}), on="t", how="outer")
# Day-ahead wind, demand and margin forecasts come from Elexon (with publish times) in harness/features.py
hh = hh.sort_values("t").drop_duplicates("t", keep="last")
hh = hh[hh.t >= "2021-01-01"]
hh.to_parquet(D + "hh.parquet", index=False)
q["hh_rows"] = len(hh)
for c in ["mid", "ssp"]:
    q[f"hh_missing_{c}_pct"] = round(100 * hh[c].isna().mean(), 2)
q["mid_zero_or_neg_pct"] = round(100 * (hh.mid <= 0).mean(), 2)
print(json.dumps(q, indent=1))
print(ev.groupby("year").agg(events=("mrid", "size"), ge200=("lost_mw", lambda s: (s >= 200).sum()), ge500=("lost_mw", lambda s: (s >= 500).sum())))
print(ev[ev.lost_mw >= 200].fuelType.value_counts().head(10))
print(ev.publish_lag_min.describe(percentiles=[.1, .5, .9]))
