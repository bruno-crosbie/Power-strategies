import pandas as pd, numpy as np
UK="Europe/London"
h=pd.read_parquet("ext/histdem.parquet"); d=pd.to_datetime(h.SETTLEMENT_DATE,format="mixed",dayfirst=False)
t=(pd.DatetimeIndex(d).tz_localize(UK).tz_convert("UTC").tz_localize(None)+pd.to_timedelta((h.SETTLEMENT_PERIOD.astype(int)-1)*30,unit="min"))
nd=pd.Series(h.ND.astype(float).to_numpy(),t).sort_index(); tsd=pd.Series(h.TSD.astype(float).to_numpy(),t).sort_index()
nd=nd[~nd.index.duplicated()]; tsd=tsd[~tsd.index.duplicated()]
H=lambda s: s.resample("h").mean()
nd,tsd=H(nd),H(tsd)
o=pd.read_parquet("opsd/gb.parquet"); f=o["GB_GBN_load_forecast_entsoe_transparency"].astype(float); a=o["GB_GBN_load_actual_entsoe_transparency"].astype(float)
# cardinal
c=pd.read_parquet("ext/cardinal.parquet")
ts=pd.to_datetime(c.FORECAST_TIMESTAMP); raw=pd.to_datetime(c.TARGETDATE)
sw=pd.to_datetime(raw.dt.strftime("%Y-%d-%m"),errors="coerce")
g1=(raw-ts.dt.normalize()).dt.days; g2=(sw-ts.dt.normalize()).dt.days
print("lead days raw",g1.value_counts().head(8).to_dict()); print("swapped",g2.value_counts().head(5).to_dict())
c["ts"]=ts; c["raw"]=raw; c["g1"]=g1; c["g2"]=g2
i=c.groupby(c._id//11*11).first(); print(i[(i._id>5000)&(i._id<9500)][["_id","TARGETDATE","ts"]].iloc[::25].to_string())
for nm,x in (("entsoe fc",f),("entsoe act",a)):
    for ref,r in (("ND",nd),("TSD",tsd)):
        e=pd.concat([x,r],axis=1).dropna(); e=e.iloc[:,0]-e.iloc[:,1]
        print(nm,ref,(e.groupby(e.index.year).agg(["mean","std"]).round(0)).T.to_string())
for k in (-1,0,1): 
    x=f.copy(); x.index=x.index+pd.Timedelta(hours=k); e=pd.concat([x,nd],axis=1).dropna(); w=e.index.month.isin([11,12,1,2]); e=(e.iloc[:,0]-e.iloc[:,1]); print("shift",k,"winter sd",round(e[w].std()),"summer sd",round(e[~w].std()))
p=pd.read_parquet("ext/hhperf.parquet"); p["dt"]=pd.to_datetime(p.Datetime); e=(p.Demand_Forecast.astype(float)-p.Demand_Outturn.astype(float)); print("NESO DA HH 2021+ error",e.groupby(p.dt.dt.year).agg(["mean","std"]).round(0).T.to_string()); print(p.Publish_Datetime.str[11:16].value_counts().head())
