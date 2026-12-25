import requests,datetime as dt,pandas as pd
from concurrent.futures import ThreadPoolExecutor as T
s=requests.Session();u="https://data.elexon.co.uk/bmrs/api/v1/datasets/FUELHH"
ds=[dt.date(2022,1,1)+dt.timedelta(7*i) for i in range(260)]
def g(d):
    out=[]
    for k in range(4):
        try:
            r=s.get(u,params={"settlementDateFrom":d,"settlementDateTo":d+dt.timedelta(6),"fuelType":["CCGT","WIND"],"format":"json"},timeout=60)
            if r.ok:return r.json()["data"]
        except Exception as e: pass
    print("fail",d);return out
with T(6) as p: rows=sum(p.map(g,ds),[])
d=pd.DataFrame(rows);d.to_parquet("fuel.parquet");print(d.shape,d.startTime.min(),d.startTime.max())
