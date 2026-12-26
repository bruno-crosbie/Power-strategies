"""Split of the unawarded winning bids: could they be offers to sell? The public file has no buy/sell flag. A seller needs a holding: seasonal awards on the path."""
import numpy as np, pandas as pd, ca_base as C
S=C.S; s=S.Store(C.D); r=pd.read_parquet(f"{C.W}/ca_fillcheck.parquet"); x=pd.read_parquet(f"{C.W}/ca_base.parquet"); L=[]
for q,g in r.groupby("q"):
    a=s.awards(q,"Seasonal"); 
    if a is None: print("no seasonal",q); continue
    k=a.TIME_OF_USE+"|"+a.SOURCE_APNODE_ID.astype(str)+"|"+a.SINK_APNODE_ID.astype(str); h=a.groupby(k).MW_AMOUNT.sum(); auc=a[a.CRR_TYPE=="AUC"].groupby(k[a.CRR_TYPE=="AUC"]).MW_AMOUNT.sum()
    kk=g.tou+"|"+g.key; L.append(g.assign(held=kk.map(h).fillna(0).values,held_auc=kk.map(auc).fillna(0).values,ours=kk.isin(x[(x.q==q)].tou+"|"+x[x.q==q].src+"|"+x[x.q==q].snk).values))
r=pd.concat(L); z=r[r.step>.05]; z=z.assign(ratio=(z.award/z.step).clip(upper=2),h=z.held>0,big=z.margin>20)
f=lambda k:z.groupby(k).agg(paths=("step","size"),mw=("step","sum"),award=("award","sum"),full=("ratio",lambda v:(v>.98).mean()),none=("ratio",lambda v:(v<.02).mean())).round(2)
print(f(["h","big"]).to_string()); print("paths we would have bid on (awarded to somebody last month)"); print(f(["ours","h"]).to_string()); o=z[z.ours&~z.h]; print(o.groupby(pd.cut(o.margin,[0,1,5,20,50,100,500,1e8])).agg(paths=("step","size"),mw=("step","sum"),award=("award","sum"),full=("ratio",lambda v:(v>.98).mean()),none=("ratio",lambda v:(v<.02).mean())).round(2).to_string())
print("by year",z.assign(y=z.q//100).groupby("y").agg(mw=("step","sum"),award=("award","sum"),none=("ratio",lambda v:(v<.02).mean())).round(2).to_string())
f(["ours","h"]).reset_index().to_csv("results/ca_fill_check.csv",index=False)
