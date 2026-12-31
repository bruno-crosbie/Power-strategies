import sys, json, urllib.parse, pandas as pd
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common'); import desk
A="https://api.neso.energy/api/3/action/datastore_search_sql?sql="; i="2e8b2ea6-cdb5-4936-8636-4ab5a3f7e350"; r=[]
for k in range(0,123000,20000): r+=json.loads(desk.get(A+urllib.parse.quote(f'SELECT "Settlement Day" AS d,"Settlement Period" AS p,"BSUoS Price GBP per MWh" AS b FROM "{i}" WHERE "_id">{k} AND "_id"<={k+20000}'),region="gb"))["result"]["records"]
d=pd.DataFrame(r); d["d"]=pd.to_datetime(d.d); d["b"]=d.b.astype(float); d["p"]=d.p.astype(int)
t=pd.DatetimeIndex(d.d).tz_localize("Europe/London").tz_convert("UTC").tz_localize(None)+pd.to_timedelta((d.p-1)*30,unit="min")
s=pd.Series(d.b.to_numpy(),t); s=s[~s.index.duplicated()].sort_index().resample("h").mean(); s.rename("bsuos").to_frame().to_parquet("ext/bsuos.parquet"); print(s.groupby(s.index.year).agg(["mean","min","max","count"]).round(2))
