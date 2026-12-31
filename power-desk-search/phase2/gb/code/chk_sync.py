# clock checks, no strategy result
import base as b, pandas as pd, numpy as np
c=b.S._load(b.B+"old","wind",None); f=b.S._load(b.B+"old","fuel",None).set_index("t").resample("h").mean(); m=b.S._load(b.B+"old","mid",None); m=m[m.vol>0].set_index("t").mid.resample("h").mean()
o=pd.read_parquet("opsd/gb.parquet")["GB_GBN_price_day_ahead"].astype(float).combine_first(pd.read_parquet("ext/n2ex_2020_21.parquet").da)
c=c[(c.t-c["pub"]>=pd.Timedelta(hours=3))].sort_values("pub").drop_duplicates("t",keep="last").set_index("t").v.astype(float)
f.index=f.index.astype("datetime64[ns]"); m.index=m.index.astype("datetime64[ns]"); o.index=o.index.astype("datetime64[ns]"); c.index=c.index.astype("datetime64[ns]")
def ch(a,x,k): # correlation of hour-to-hour changes
    a=a.copy(); a.index=a.index+pd.Timedelta(hours=k); j=pd.concat([a,x],axis=1).dropna(); j.columns=["a","x"]; d=j.diff()[(j.index.to_series().diff()==pd.Timedelta(hours=1))].dropna(); s=d.index.month.isin([5,6,7,8]); w=d.index.month.isin([11,12,1,2]); g=d.index.year
    r=lambda q:round(np.corrcoef(q.a,q.x)[0,1],3); return {"summer":r(d[s]),"winter":r(d[w]),**{y:r(d[g==y]) for y in range(2017,2022)}}
for nm,a,x in (("wind forecast to outturn",c,f.windo),("auction to MID",o,m)):
    for k in (-1,0,1): print(nm,k,ch(a,x,k))
j=pd.concat([o,m],axis=1).dropna(); j.columns=["da","mid"]; print((j.mid-j.da).groupby(j.index.year).agg(["mean","std","count"]).round(2))
print(m.index.min(), o.isna().groupby(o.index.to_period("Q")).sum()[lambda s:s>0])
