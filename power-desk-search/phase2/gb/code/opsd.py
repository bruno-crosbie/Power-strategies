import sys, pandas as pd
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common'); import desk
p="/home/user/desk/phase2/gb/opsd/ts60.csv"
desk.get("https://media.githubusercontent.com/media/AgustinGodoy7/Archivos-BigData/HEAD/time_series_60min_singleindex.csv",p,region="gb")
h=pd.read_csv(p,nrows=1).columns
c=[x for x in h if x.startswith("GB_") ]; print(c)
d=pd.read_csv(p,usecols=["utc_timestamp"]+[x for x in c if "price" in x or "load_forecast" in x or "load_actual" in x or "solar" in x or "wind" in x])
d["t"]=pd.to_datetime(d.utc_timestamp).dt.tz_localize(None); d=d.drop(columns="utc_timestamp").set_index("t").astype("float32")
d.to_parquet("/home/user/desk/phase2/gb/opsd/gb.parquet")
print(d.describe().T); 
for x in d: s=d[x].dropna(); print(x,s.index.min(),s.index.max(),len(s)); 
x=d["GB_GBN_price_day_ahead"]; print(x.groupby(x.index.to_period("M")).count().to_string())
