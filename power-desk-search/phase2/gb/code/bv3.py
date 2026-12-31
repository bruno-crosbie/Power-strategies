import sys, json, pandas as pd, os
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common'); import desk
B="https://data.elexon.co.uk/bmrs/api/v1/market-reports/"; O="/home/user/desk/phase2/gb/bvp/"; os.makedirs(O,exist_ok=True)
def f(m):
    p=O+f"bvp_{m:%Y%m}.parquet"
    if os.path.exists(p): return
    e=min(m+pd.offsets.MonthEnd(0),pd.Timestamp("2026-12-23")); o=[]
    for rt in ("","&runType=BM"):
        r=json.loads(desk.get(B+f"best-view-prices/stream?fromDate={m:%Y-%m-%d}&toDate={e:%Y-%m-%d}{rt}",region="gb")); x=pd.DataFrame(r)
        if len(x): x["which"]="BM" if rt else "best"; o.append(x)
    if o: pd.concat(o).to_parquet(p)
def g(m):
    p=O+f"pipd_{m:%Y%m}.parquet"
    if os.path.exists(p): return
    e=min(m+pd.offsets.MonthEnd(0),pd.Timestamp("2026-12-20")); o=[]
    for a in pd.date_range(m,e,freq="8D"):
        b=min(a+pd.Timedelta(days=7),e); r=json.loads(desk.get(B+f"party-imbalanced-position-daily/stream?fromDate={a:%Y-%m-%d}&toDate={b:%Y-%m-%d}",region="gb")); 
        if r: o.append(pd.DataFrame(r))
    if o: pd.concat(o).to_parquet(p)
    else: print("none",m.date())
M=lambda a,b:list(pd.date_range(a,b,freq="MS"))
with ThreadPoolExecutor(3) as ex: list(ex.map(f,M("2016-01-01","2026-12-01")))
print("bvp done",flush=True)
with ThreadPoolExecutor(3) as ex: list(ex.map(g,M("2019-10-01","2026-12-01")))
print("pipd done")
