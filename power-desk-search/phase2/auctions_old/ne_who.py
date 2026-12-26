"""profit of every holder in the New England monthly auctions, 2013-02 to 2026-11, at clearing price; writes scratch only"""
import ne_fast as Q, numpy as np, pandas as pd
F=Q.load(); a=F.all_awards.copy(); s=F.ix[a.src].values; t=F.ix[a.snk].values
pay=np.full(len(a),np.nan); a=a.reset_index(drop=True)
for (m,c),i in a.groupby(["pm","cls"]).indices.items():
    v=F.mon.get((m,c)); 
    if v is not None: pay[i]=v[t[i]]-v[s[i]]
sg=np.where(a.bs=="BUY",1,-1); a["pay"]=sg*a.mw*pay; a["cost"]=sg*a.mw*a.px; a["net"]=a.pay-a.cost; a["roseton"]=a.srcn.str.contains("ROSETON")|a.snkn.str.contains("ROSETON"); a["fwd"]=a.am!=a.pm; a=a[np.isfinite(pay)]
a["year"]=a.pm.dt.year; a[["am","pm","cid","cust","cls","mw","bs","pay","cost","net","roseton","fwd","year"]].assign(am=a.am.astype(str),pm=a.pm.astype(str)).to_parquet(f"{Q.N.W}/who.parquet")
z=a[~a.roseton]; g=z.groupby("cust").agg(net=("net","sum"),cost=("cost","sum"),mw=("mw","sum"),y=("year","nunique")).sort_values("mw",ascending=False); g["net"]/=1e3; g["cost"]/=1e3
print(len(g),"holders"); print(g.head(75).round(0).to_string()); print("total by year",z.groupby("year")[["pay","cost","net"]].sum().round(-3).to_string())
