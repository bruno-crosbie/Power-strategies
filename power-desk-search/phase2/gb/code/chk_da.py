# price-free of any strategy result: agreement of auction copies
import pandas as pd, numpy as np, glob, csv, io
o=pd.read_parquet("opsd/gb.parquet")["GB_GBN_price_day_ahead"].dropna().astype(float)
R=[]
for p in glob.glob("ext/elecsim/*.csv"):
    rows=list(csv.reader(io.StringIO(open(p,encoding="utf-8-sig").read().replace("\xa0"," "))))
    hd=[i for i,r in enumerate(rows) if r and r[0]=="UK time"][0]; dates=rows[hd][2:]
    for r in rows[hd+1:]:
        if len(r)<3 or " - " not in r[0]: continue
        h=int(r[1][:2])                     # CET/CEST label start
        for d,v in zip(dates,r[2:]):
            v=v.replace(",",".").strip()
            if v in("","-"): continue
            try: R.append((pd.to_datetime(d,dayfirst=True)+pd.Timedelta(hours=h),float(v)))
            except ValueError: pass
n=pd.DataFrame(R,columns=["cet","p"]).dropna().drop_duplicates("cet").set_index("cet").p
n.index=pd.DatetimeIndex(n.index).tz_localize("Europe/Paris",ambiguous="NaT",nonexistent="NaT").tz_convert("UTC").tz_localize(None); n=n[n.index.notna()].sort_index()
print("elecsim",len(n),n.index.min(),n.index.max())
for k in (-2,-1,0,1,2):
    s=o.copy(); s.index=s.index+pd.Timedelta(hours=k); j=pd.concat([s,n],axis=1,join="inner").dropna(); dd=(j.iloc[:,0]-j.iloc[:,1]).abs(); 
    w=j.index.month.isin([11,12,1,2]); print(k,len(j),"mean abs",round(dd.mean(),3),"share within 0.01",round((dd<0.011).mean(),3),"winter",round(dd[w].mean(),3),"summer",round(dd[~w].mean(),3))
m=pd.read_csv("ext/mons.csv"); print(m.head(3)); 

# label 23:00 of delivery day D is 23:00 UK on D-1
h=m.start_time_uk.str[:2].astype(int); d=pd.to_datetime(m.date)
for name,cet in (("day label",(d+pd.to_timedelta((h+1)%24,unit="h"))),):
    ix=pd.DatetimeIndex(cet).tz_localize("Europe/Paris",ambiguous="NaT",nonexistent="NaT").tz_convert("UTC").tz_localize(None)
    q=pd.Series(m.value.to_numpy(float),ix); q=q[q.index.notna()]; print("dups",q.index.duplicated().sum()); q=q[~q.index.duplicated()].sort_index()
    for k in (-1,0,1):
        s=o.copy(); s.index=s.index+pd.Timedelta(hours=k); j=pd.concat([s,q],axis=1,join="inner").dropna(); dd=(j.iloc[:,0]-j.iloc[:,1]).abs(); print(name,k,len(j),round(dd.mean(),3),"within .01",round((dd<.011).mean(),3))
    full=pd.date_range(q.index.min(),q.index.max(),freq="h"); mi=full.difference(q.index); print(len(q),"missing hours",len(mi),sorted({str(x.date()) for x in mi}))
q.rename("da").to_frame().to_parquet("ext/n2ex_2020_21.parquet"); n.rename("da").to_frame().to_parquet("ext/n2ex_2018.parquet")
