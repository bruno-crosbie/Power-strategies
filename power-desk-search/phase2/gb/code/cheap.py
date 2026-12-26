import fit as F, pandas as pd, numpy as np
E=F.E; B=E.b.B; R=E.OUT+"results/"; H=pd.read_parquet(B+"H_all.parquet"); D=F.load("base"); sf=pd.read_parquet(B+"sip_final.parquet").sipf
P=(("2023-01-01","2025-12-31"),("2026-01-01","2026-12-23")); rows=[]
def go(n,o,ex="sip",c=0.5,H=H):
    h=E.hourly(H,o,cost=c,exit=ex)
    for s,e in P:
        r=E.show(n+(" USED" if s>"2026" else ""),h,s,e,"cheap variants"); rows.append(dict(test=n,period="2026 used" if s>"2026" else "2023-25",mwh=round(r["mwh"]),net=round(r["net"]),net_per_mwh=round(r["net_per_mwh"],2),t=round(r["t"],2),sharpe=round(r["sharpe"],2)))
for t in (0,1,2,3,4,5,7,10): go(f"threshold {t}",F.make(D,th=float(t)))
o=F.make(D)
go("ridge only",F.make(D,mix=0)); go("trees only",F.make(D,mix=1)); go("no size cut",F.make(D,size=False)); go("no tight-day rule",F.make(D,tight=False))
go("exit MID, cost 1.5",o,"mid",1.5); go("exit half MID, cost 1.0",o,"half",1.0); go("exit MID, no cost",o,"mid",0.0)
b=o.copy(); b["p_sell"]=np.nan; go("buys only",b); b=o.copy(); b["p_buy"]=np.nan; go("sells only",b)
H1=H.copy()
# placebo and naive controls
for k in (7,14,28): 
    z=o.copy(); 
    for c in ("p_buy","p_sell"): z[c]=o[c].groupby(o.index.hour).shift(k)
    go(f"orders {k} days late",z)
z=o.copy(); z["p_buy"]=np.nan; z["p_sell"]=-9e3; go("always sell",z)
X,aux=F.S.features_a(H); a=aux.reindex(o.index)
for w in (0.1,0.2): z=o.copy(); z["p_buy"]=a.p7-w*a.lev; z["p_sell"]=a.p7+w*a.lev; go(f"band {w} round last week",z)
pd.DataFrame(rows).to_csv(R+"variants.csv",index=False)
