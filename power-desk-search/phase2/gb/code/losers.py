import sys, json, pandas as pd, numpy as np
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common'); import desk
B="/home/user/desk/phase2/gb/"; U="https://data.elexon.co.uk/bmrs/api/v1/market-reports/party-imbalanced-position-period/stream"
D=pd.Series(pd.date_range("2023-01-01","2025-12-31")).sample(60,random_state=3).sort_values(); H=pd.read_parquet(B+"H_search.parquet"); sf=pd.read_parquet(B+"sip_final_hh.parquet").sipf; A=pd.read_parquet(B+"A.parquet")
def f(d):
    x=pd.DataFrame(json.loads(desk.get(U+f"?fromDate={d:%Y-%m-%d}&toDate={d:%Y-%m-%d}",region="gb")))
    c=x.groupby("bscPartyId").agg(ce=("creditedEnergyVolume","sum"),mv=("mvrnToCreditedEnergy","sum"),ac=("creditedEnergyVolume",lambda s:s.abs().sum()),am=("mvrnToCreditedEnergy",lambda s:s.abs().sum()),a2=("mvrnFromCreditedEnergy",lambda s:s.abs().sum()))
    e=c.ce; k=np.where((c.ac+c.am+c.a2)==0,"trading only",np.where(e<0,"suppliers (net demand)","generators (net output)")); x["k"]=x.bscPartyId.map(pd.Series(k,c.index))
    t=pd.DatetimeIndex(pd.to_datetime(x.settlementDate)).tz_localize("Europe/London").tz_convert("UTC").tz_localize(None)+pd.to_timedelta((x.settlementPeriod-1)*30,unit="min"); t=pd.DatetimeIndex(t); x["t"]=t; x["v"]=x.energyImbalanceVolume; x["g"]=x.v*(sf.reindex(t).to_numpy()-H.da.reindex(t.floor("h")).to_numpy()); x["q"]=A.q.reindex(t.floor("h")).to_numpy()
    x["pos"]=x.v.clip(lower=0); x["neg"]=x.v.clip(upper=0); x["a"]=x.v.abs(); return x.groupby(["t","k"]).agg(v=("v","sum"),a=("a","sum"),g=("g","sum"),q=("q","first")).reset_index()
with ThreadPoolExecutor(2) as ex: z=pd.concat(list(ex.map(f,D)))
z.to_parquet(B+"losers.parquet"); r=z.groupby("k").agg(net=("v","sum"),gross=("a","sum"),value=("g","sum")); r["value_per_mwh_gross"]=r.value/r.gross; r["net_mwh_per_half_hour"]=r.net/z.t.nunique(); print(r.round(2))
z["side"]=np.sign(z.q); print(z.groupby(["side","k"]).agg(v=("v","mean"),g=("g","sum"),a=("a","sum")).round(2)); 
r.round(2).to_csv("/home/user/power-strategies/power-desk-search/phase2/gb/results/who_pays.csv")
