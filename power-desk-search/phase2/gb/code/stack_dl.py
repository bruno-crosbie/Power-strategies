import sys, json, pandas as pd, numpy as np, os
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common'); import desk
B="/home/user/desk/phase2/gb/"; U="https://data.elexon.co.uk/bmrs/api/v1/balancing/settlement/"; os.makedirs(B+"stack",exist_ok=True)
H=pd.read_parquet(B+"H_search.parquet"); o=pd.read_parquet(B+"o_val_frozen.parquet"); o=o[o.dd>="2023-01-01"]
da=H.da.reindex(o.index); q=o["size"]*((da<=o.p_buy)*1.0-(da>=o.p_sell)*1.0); q=q[(q!=0)&da.notna()&H.sip.reindex(o.index).notna()]
rng=np.random.default_rng(7); n=int(sys.argv[1]); pick=q.sample(n,random_state=7).sort_index(); pick.rename("q").to_frame().to_parquet(B+"stack_pick.parquet"); print(len(q),"filled hours; sample",n)
hh=[t+pd.Timedelta(minutes=m) for t in pick.index for m in (0,30)]
def f(t):
    p=B+f"stack/{t:%Y%m%d%H%M}.parquet"
    if os.path.exists(p): return
    l=t.tz_localize("UTC").tz_convert("Europe/London"); d=l.strftime("%Y-%m-%d"); sp=int((t.tz_localize("UTC")-l.normalize().tz_convert("UTC")).total_seconds()//1800)+1
    s=json.loads(desk.get(U+f"system-prices/{d}/{sp}",region="gb"))["data"][0]; r=[]
    for bo in ("bid","offer"):
        x=json.loads(desk.get(U+f"stack/all/{bo}/{d}/{sp}",region="gb"))["data"]
        if x: x=pd.DataFrame(x)[["sequenceNumber","cadlFlag","soFlag","storProviderFlag","repricedIndicator","reserveScarcityPrice","originalPrice","volume","arbitrageAdjustedVolume","nivAdjustedVolume","parAdjustedVolume","finalPrice"]]; x["bo"]=bo; r.append(x)
    if not r: return
    x=pd.concat(r); x["sip"]=s["systemSellPrice"]; x["niv"]=s["netImbalanceVolume"]; x["repl"]=s["replacementPrice"]; x["adj"]=(s["buyPriceAdjustment"] or 0); x.astype({c:"float64" for c in x if c not in("bo","cadlFlag","soFlag","storProviderFlag","repricedIndicator")}).to_parquet(p)
with ThreadPoolExecutor(4) as ex: list(ex.map(f,hh))
print("done",len(os.listdir(B+"stack")))
