import sys, json, pandas as pd, os
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common'); import desk
B="https://data.elexon.co.uk/bmrs/api/v1/market-reports/party-imbalanced-position-period/stream"; O="/home/user/desk/phase2/gb/pipp/"; os.makedirs(O,exist_ok=True)
g=pd.read_parquet("/home/user/desk/phase2/gb/party_month.parquet"); g=g[g.to&(g.m>="202210")]; P=g.groupby("bscPartyId").im.sum().sort_values(ascending=False).head(30).index
def f(a):
    p,y=a; o=O+f"{p}_{y}.parquet"
    if os.path.exists(o): return
    r=[]
    for h in ((f"{y}-01-01",f"{y}-06-30"),(f"{y}-07-01",f"{y}-12-31" if y<2026 else "2026-12-20")):
        r+=json.loads(desk.get(B+f"?fromDate={h[0]}&toDate={h[1]}&bscPartyId={p}",region="gb"))
    if r: pd.DataFrame(r)[["settlementDate","settlementPeriod","settlementRunType","energyImbalanceVolume","ecvnVolume","energyImbalanceCashflow"]].to_parquet(o)
with ThreadPoolExecutor(3) as ex: list(ex.map(f,[(p,y) for p in P for y in (2022,2023,2024,2025,2026) if g[(g.bscPartyId==p)&(g.m.str[:4]==str(y))].im.sum()>3000]))
print("done",list(P))
