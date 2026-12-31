import engine as E, pandas as pd, numpy as np
B=E.b.B; R=E.OUT+"results/"; H=pd.read_parquet(B+"H_old.parquet"); o=pd.read_parquet(B+"o_old.parquet"); h=E.hourly(H,o); h["net"]=h.gross-h.cost; s,e="2017-10-01","2021-06-24"
d=E.daily(h,s,e); d["net"]=d.gross-d.cost; d.round(2).to_csv(R+"daily_older_2017_2021.csv"); r=E.desk.score(d,start=s,end=e); print({k:r[k] for k in ("half1","half2","worst","max_drawdown","traded","net_double_cost","net_ex_best","sharpe")})
A=h.join(H[["da","mid","sip","niv","hr"]]); A["side"]=np.where(A.q>0,"buy","sell"); A["season"]=A.dd.dt.month.map(lambda m:"winter" if m in(12,1,2) else "spring" if m<6 else "summer" if m<9 else "autumn"); A["efa"]=((A.hr+1)%24)//4+1; A["year"]=A.dd.dt.year; A["system"]=pd.cut(A.niv,[-9999,-300,-100,100,300,9999],labels=["long 300+","long 100-300","within 100","short 100-300","short 300+"])
rows=[]
for k in ("year","side","season","efa","system"):
    for v,g in A[A.q!=0].groupby(k,observed=True):
        n=g.groupby("dd").net.sum().reindex(d.index,fill_value=0.0); m=(d.index.year==v) if k=="year" else np.ones(len(d),bool); rows.append((k,v,round(g.mwh.sum()),round(g.net.sum()),round(g.net.sum()/g.mwh.sum(),2),round(E.desk.nw_t(n[m]),2),round((g.net>0).mean(),3)))
pd.DataFrame(rows,columns=["group","value","mwh","net","net_per_mwh","t","hours_won"]).to_csv(R+"older_breakdown.csv",index=False); print(pd.DataFrame(rows).to_string())
for ex,c in (("mid",1.5),("mid",0.0)): E.show(f"OLDER diag exit {ex} cost {c}",E.hourly(H,o,cost=c,exit=ex),s,e,"diagnostic after the score")
for k in (7,14): 
    z=o.copy()
    for c in ("p_buy","p_sell"): z[c]=o[c].groupby(o.index.hour).shift(k)
    E.show(f"OLDER diag orders {k} days late",E.hourly(H,z),s,e,"placebo")
z=o.copy(); z["p_buy"]=np.nan; z["p_sell"]=-9e3; E.show("OLDER diag always sell",E.hourly(H,z),s,e,"naive")
w=d.nsmallest(5,"net").net; print(w); print(d.nlargest(5,"net").net)
