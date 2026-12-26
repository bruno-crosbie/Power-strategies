"""Demand forecast for 2016-2020 in NDF terms (national demand, half-hourly, UTC), copied from the power desk search. No price is used.
Needs MEGA_DATA/ext/{histdem,cardinal}.parquet (NESO) and MEGA_DATA/opsd/gb.parquet (Open Power System Data)."""
import os
import pandas as pd, numpy as np
UK="Europe/London"; B=os.environ.get("MEGA_DATA",os.path.join(os.path.dirname(os.path.abspath(__file__)),"data"))+"/"
def nd_half():
    h=pd.read_parquet(B+"ext/histdem.parquet"); d=pd.to_datetime(h.SETTLEMENT_DATE,format="mixed")
    t=pd.DatetimeIndex(d).tz_localize(UK).tz_convert("UTC").tz_localize(None)+pd.to_timedelta((h.SETTLEMENT_PERIOD.astype(int)-1)*30,unit="min")
    s=pd.Series(h.ND.astype(float).to_numpy(),t); return s[~s.index.duplicated()].sort_index().asfreq("30min")
def cardinal():
    c=pd.read_parquet(B+"ext/cardinal.parquet").sort_values("_id"); pass
    ts=pd.to_datetime(c.FORECAST_TIMESTAMP).to_numpy(); raw=pd.to_datetime(c.TARGETDATE); sw=pd.to_datetime(raw.dt.strftime("%Y-%d-%m"),errors="coerce")
    cp=c.CARDINALPOINT.astype(str).to_numpy(); new=np.r_[True,(c.TARGETDATE.to_numpy()[1:]!=c.TARGETDATE.to_numpy()[:-1])]; blk=new.cumsum()
    c["blk"]=blk; dates={}; last=pd.Timestamp("2018-01-01")
    for b,i in c.groupby("blk").head(1).groupby("blk")["_id"].first().items():
        r,s=raw[c._id==i].iloc[0],sw[c._id==i].iloc[0]
        cand=[x for x in (r,s) if pd.notna(x)]; k=min(cand,key=lambda x:abs((x-last).days-1)); dates[b]=k
        if abs((k-last).days)<40: last=k
    c["day"]=c.blk.map(dates); c["ts"]=ts
    c["st"]=c.CP_ST_TIME.astype(int); c["en"]=c.CP_END_TIME.astype(int); c["f"]=c.FORECASTDEMAND.astype(float)
    return c.drop_duplicates(["day","CARDINALPOINT","st"],keep="first").sort_values(["day","st"])
def ndf_cardinal(nd):
    c=cardinal(); ref=nd.shift(48*7).fillna(nd.shift(48*14)); loc=nd.index.tz_localize("UTC").tz_convert(UK)
    m=(loc.hour*60+loc.minute); day=pd.DatetimeIndex(loc.tz_localize(None)).normalize(); R=pd.DataFrame({"m":m,"r":ref.to_numpy()},index=nd.index)
    g={k:v for k,v in R.groupby(day)}; P=[]
    for d,x in c.groupby("day"):
        v=g.get(d)
        if v is None or v.r.isna().any(): continue
        for ty,a,b,f in zip(x.CP_TYPE,x.st,x.en,x.f):
            a,b=a//100*60+a%100,b//100*60+b%100; w=v[(v.m>=a)&(v.m<=b)]
            if not len(w): continue
            i=w.r.idxmax() if ty=="P" else w.r.idxmin() if ty=="T" else w.index[0]
            P.append((i,f/w.r[i],d))
    P=pd.DataFrame(P,columns=["t","k","d"]).sort_values("t")
    # each day: own ratios, joined to the previous day's last ratio, flat after its own last point (nothing from later forecasts)
    o={}
    for d,x in P.groupby("d"):
        v=g[d]; k=np.interp(v.index.asi8,x.t.astype("datetime64[ns]").astype("int64") if False else pd.DatetimeIndex(x.t).as_unit(v.index.unit).asi8,x.k); o[d]=pd.Series(k*v.r.to_numpy(),v.index)
    return pd.concat(o.values()).sort_index(), c
def ndf_entsoe(nd):
    f=pd.read_parquet(B+"opsd/gb.parquet")["GB_GBN_load_forecast_entsoe_transparency"].astype(float)
    n=nd.resample("h").mean().reindex(f.index); e=(n-f); H=e.groupby(e.index.hour).transform(lambda s:s.rolling(21,min_periods=10).mean().shift(2))
    return f+H
if __name__=="__main__":
    nd=nd_half(); x,c=ndf_cardinal(nd); n=nd.resample("h").mean(); xh=x.resample("h").mean(); e=xh-n
    print("cardinal days",c.day.nunique(),c.day.min(),c.day.max(),"half hours",len(x)); print((e.groupby(e.index.to_period("Q")).agg(["mean","std","count"])).round(0).T.to_string())
    y=ndf_entsoe(nd); e2=y-n; print("entsoe mapped"); print((e2.groupby(e2.index.to_period("Q")).agg(["mean","std","count"])).round(0).T.to_string())
    p=n.shift(168)-n; print("last week",p.groupby(p.index.year).std().round(0).to_dict())
    alld=pd.date_range("2018-01-02","2021-06-30"); print("missing days",len(alld.difference(pd.DatetimeIndex(c.day.unique()))),list(alld.difference(pd.DatetimeIndex(c.day.unique())).strftime("%Y-%m-%d"))[:40])
    xh.rename("v").to_frame().to_parquet(B+"ext/ndf_card.parquet"); y.rename("v").to_frame().to_parquet(B+"ext/ndf_ent.parquet")
