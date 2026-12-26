"""August 2015 position: owners, past payouts, other holders, market total. Counts and settled facts only."""
import ne_fast as Q, numpy as np, pandas as pd
N=Q.N; S=Q.S; F=Q.load(); W=N.W; nm=pd.Series(F.names); aw=F.all_awards
P8=pd.Period("2015-08"); dup=aw.assign(d=aw.duplicated(keep="first")); y=dup.groupby(dup.am.dt.year).d.mean().round(3); print("identical award rows share by year",y.to_dict())
o=pd.read_parquet(f"{W}/ne_ftr_book_older.parquet"); a=o[o.month=="2015-08"].nsmallest(5,"net")[["rule","cls","src","snk","mw","limit","ref","m12" if "m12" in o else "price","price","pay","net"]]; print(a.round(1).to_string())
s,t=a.src.iloc[0],a.snk.iloc[0]
H=[(str(P8-k),round(float(F.path(F.mon,(P8-k,"ONPEAK"),F.ix[s],F.ix[t])),1)) for k in range(0,30)]; print("payouts",H)
print("clearing",[(str(P8-k),round(float(F.path(F.pr,(P8-k,P8-k,"ONPEAK"),F.ix[s],F.ix[t])),1)) for k in range(0,14)])
g=aw[(aw.pm.isin([P8-1,P8]))&(aw.src==s)&(aw.snk==t)&(aw.cls=="ONPEAK")]; print(g[["am","cust","bs","mw","px"]].to_string())
rep=N.monthly_report(); v=rep.loc[(P8,"ONPEAK")]; pocket=v[v>30000].index; print("pocket nodes",[nm.get(i,i) for i in pocket])
z=aw[(aw.pm==P8)&(aw.cls=="ONPEAK")&(aw.src.isin(pocket)^aw.snk.isin(pocket))]; z=z.assign(pay=np.where(z.bs=="BUY",1,-1)*z.mw*(z.snk.map(v)-z.src.map(v)),cost=np.where(z.bs=="BUY",1,-1)*z.mw*z.px)
b=z.groupby("cust")[["mw","pay","cost"]].sum().sort_values("pay"); print((b/1).round(0).to_string())
q=aw[aw.pm==P8]; q=q.assign(v=[(rep.loc[(P8,c)]) is None for c in q.cls]) if False else q
tot=0
for c in S.CLS:
    r=rep.loc[(P8,c)]; k=q[q.cls==c]; p=np.where(k.bs=="BUY",1,-1)*k.mw*(k.snk.map(r)-k.src.map(r)); print(c,"monthly awards net payout",round(np.nansum(p)),"positive",round(np.nansum(p[p>0])))
