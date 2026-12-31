"""faults check of the older-year run: duplicates, funding, the August 2015 position. No new score."""
import ne_fast as Q, numpy as np, pandas as pd
N=Q.N; S=Q.S; F=Q.load(); W=N.W
o=pd.read_parquet(f"{W}/ne_ftr_book_older.parquet")
k=["auction","month","cls","src","snk"]
print("orders",len(o),"exact dup incl rule",o.duplicated(k+["rule"]).sum(),"same path by two rules (prompt)",o.duplicated(k).sum())
f=o[o.fill]; g=f.groupby(k).mw.sum(); print("max MW on one path",g.max(),"share of fills' paths above 10MW",(g>10.01).mean())
d=f[f.duplicated(k,keep=False)]; print("net on doubled paths",d.net.sum())
print("lost fills (no payout)",o.lost.sum(), "net",o[o.lost].net.sum())
cp,r=N.archive()
print("archive clearing price dup node rows",cp.duplicated(["am","cls","id"]).sum(),"with different price",(cp.groupby(["am","cls","id"]).px.nunique()>1).sum())
print("award rows fully duplicated",r.duplicated().sum(),"of",len(r)); q=r[r.duplicated(keep=False)]; print(q.groupby("am").size().sort_values().tail(3).to_dict())
# award price = sink - source?
P=cp.groupby(["am","cls","id"]).px.first(); a=r.merge(P.rename("ps").reset_index().rename(columns=dict(id="src")),on=["am","cls","src"]).merge(P.rename("pk").reset_index().rename(columns=dict(id="snk")),on=["am","cls","snk"])
e=(a.px-(a.pk-a.ps)).abs(); print("award vs node price: share within 0.03",(e<.03).mean(),"rows",len(a),"of",len(r)); print(e.groupby(a.am).apply(lambda z:(z>.03).mean()).nlargest(4).to_dict())
# monthly report check Aug 2015
rep=N.monthly_report(); nm=pd.Series(F.names)
for c in S.CLS:
    v=rep.loc[(pd.Period("2015-08"),c)].dropna()/S._hours(pd.Period("2015-08"),c); w=v.sort_values(ascending=False)
    print(c,"nodes",len(v),"avg cong >20 $/MWh:",(v>20).sum()); print({nm.get(i,i):round(x,2) for i,x in w.head(14).items()})
rm=rep.div([S._hours(m,c) for m,c in rep.index],axis=0); mx=rm.abs().max(axis=1); print("largest |monthly avg|",mx.nlargest(8).round(1).to_dict())
