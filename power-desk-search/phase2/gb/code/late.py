import ver as V, fit as F, pandas as pd, numpy as np
E=V.E; nw=E.desk.nw_t; I=pd.read_parquet(V.B+"H_all.parquet"); H=V.final(I); o=F.make(F.load("base")); Ho=V.final(pd.read_parquet(V.B+"H_old.parquet")); oo=pd.read_parquet(V.B+"o_old.parquet"); r=[]
def sh(o,k):
    z=o.copy()
    for c in("p_buy","p_sell"): z[c]=o[c].groupby(o.index.hour).shift(k)
    return z
for n,HH,oo_,a,b in (("2017-21 older",Ho,oo,"2017-10-01","2021-06-24"),("2023-25",H,o,"2023-01-01","2025-12-31"),("2026 used",H,o,"2026-01-01","2026-12-23")):
    f=E.daily(E.hourly(HH,oo_),a,b); f=f.gross-f.cost
    for k in (7,14,21,28):
        l=E.daily(E.hourly(HH,sh(oo_,k)),a,b); m=l.mwh.sum(); l=l.gross-l.cost; d=f-l; r.append((n,k,round(f.sum()),round(nw(f),2),round(l.sum()),round(l.sum()/m,2),round(nw(l),2),round(d.sum()),round(nw(d),2)))
r=pd.DataFrame(r,columns=["period","days_late","net_rule","t_rule","net_late","late_per_mwh","t_late","difference","t_difference"]); print(r.to_string()); r.to_csv(E.OUT+"results/late_orders_control.csv",index=False)
# second half of the older period, final years pooled
f=E.daily(E.hourly(Ho,oo),"2017-10-01","2021-06-24"); f=f.gross-f.cost
for a,b in (("2017-10-01","2019-12-31"),("2020-01-01","2021-06-24"),("2020-03-23","2020-08-31")): print(a,b,round(f[a:b].sum()),"t",round(nw(f[a:b]),2))
g=pd.concat([f,E.daily(E.hourly(H,o),"2026-01-01","2026-12-23").pipe(lambda d:d.gross-d.cost)]); print("both unseen periods pooled t",round(nw(g.to_numpy()),2),"S",round(g.mean()/g.std()*365**.5,2))
