import pandas as pd, numpy as np, re
D=__import__("os").environ.get("REMIT_DATA", __import__("os").environ.get("REMIT_DATA", "/mnt/project-files/remit/data")) + "/"
ev=pd.read_parquet(D+"events.parquet")
ev=ev[ev.publishTime<"2024-01-01"].sort_values("publishTime").copy()
h=pd.read_parquet(D+"hh_features.parquet").set_index("t").sort_index()
edge=(h.mid-h.baseline)
ev["frac"]=ev.lost_mw/ev.normalCapacity
ev["is_ic"]=ev.affectedUnit.fillna("").str.startswith("I_")|ev.assetId.fillna("").str.startswith("I_")
ev["planned"]=ev.cause.fillna("").str.contains("plan|commission|test|ambient|compliance|maint", case=False)
# previous event for same unit within 24h
ev["prev_gap_h"]=ev.groupby("affectedUnit").publishTime.diff().dt.total_seconds()/3600
c=ev[(ev.eventType=="Production unavailability")&~ev.is_ic&(ev.lost_mw>=400)].copy()
print(len(c))
entry=(c.publishTime+pd.Timedelta("15min")).dt.ceil("30min")
def win(entry,end):
    ix=h.index.tz_convert(None).values; i0=ix.searchsorted(np.asarray(entry,dtype='datetime64[ns]')); i1=ix.searchsorted(np.asarray(end,dtype='datetime64[ns]'))
    cs=np.concatenate([[0],np.nancumsum(edge.fillna(0).values)]); n=np.concatenate([[0],np.cumsum(edge.notna().values)])
    k=n[i1]-n[i0]; return np.where(k>0,(cs[i1]-cs[i0])/np.maximum(k,1),np.nan),k
for H in [1,2,4,6,12]:
    c[f"e{H}"],_=win(entry.dt.tz_convert(None).values,(entry+pd.Timedelta(hours=H)).dt.tz_convert(None).values)
    endc=np.minimum((entry+pd.Timedelta(hours=H)).dt.tz_convert(None).values, c.eventEndTime.dt.tz_convert(None).fillna(pd.Timestamp('2100-01-01')).values)
    c[f"c{H}"],c[f"n{H}"]=win(entry.dt.tz_convert(None).values,endc)
c["yr"]=c.publishTime.dt.year
c["lagb"]=pd.cut(c.publish_lag_min,[-1e9,-60,-15,0,15,60,240,1440,1e9])
c["fresh"]=c.prev_gap_h.isna()|(c.prev_gap_h>24)
cols=["e1","e2","e4","e6","e12","c2","c6","c12"]
print(c.groupby("lagb")[cols].agg(["mean"]).round(1).assign(n=c.groupby("lagb").size()))
base=c[(c.publish_lag_min.between(-15,60))]
print("fresh/planned"); print(base.groupby(["fresh","planned"])[cols].mean().round(1).assign(n=base.groupby(["fresh","planned"]).size()))
b=base[base.fresh&~base.planned]
b["Lb"]=pd.cut(b.lost_mw,[400,500,600,800,1000,3000])
print(b.groupby(["Lb"])[cols].mean().round(1).assign(n=b.groupby("Lb").size()))
print(b.groupby(["yr"])[cols].mean().round(1).assign(n=b.groupby("yr").size()))
print(b.groupby(["fuelType"])[cols].mean().round(1).assign(n=b.groupby("fuelType").size()))
b["fb"]=pd.cut(b.frac,[0,.5,.8,.99,1])
print(b.groupby(["fb"])[cols].mean().round(1).assign(n=b.groupby("fb").size()))
b["hr"]=entry.loc[b.index].dt.tz_convert("Europe/London").dt.hour//4*4
print(b.groupby(["hr"])[cols].mean().round(1).assign(n=b.groupby("hr").size()))
b["db"]=pd.cut(b.duration_h,[0,1,2,4,8,24,1e6])
print(b.groupby(["db"])[cols].mean().round(1).assign(n=b.groupby("db").size()))
b.to_pickle("/tmp/F_b.pkl")
