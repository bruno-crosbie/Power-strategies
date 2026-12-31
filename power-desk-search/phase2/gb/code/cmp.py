import ver as V, fit as F, pandas as pd, numpy as np, os
I=pd.read_parquet(V.B+"H_all.parquet"); H=V.final(I); rk=V.risk(I); fr=pd.Series(V.S._fills(H,F.make(F.load("base"))),F.load("base")["ix"]); S={"frozen":fr,"A":V.volume(F.load("verA"),H,rk)}
if os.path.exists(V.B+"fit/verB.pkl"): S["B"]=V.volume(F.load("verB"),H,rk)
nw=V.E.desk.nw_t; D={}
for mw in (1,10):
    for k,q in S.items(): 
        d=V.pnl(H,q[q.index>="2022-12-31 23:00"],mw); x=d.groupby("dd")[["gross","cost"]].sum(); D[k,mw]=x.gross-x.cost
D=pd.DataFrame(D).fillna(0); 
for mw in (1,10):
    for k in S:
        if k!="frozen":
            for a,b in V.P: z=(D[k,mw]-D["frozen",mw])[a:b]; print(k,mw,a[:4],"difference",round(z.sum()),"t",round(nw(z),2),"corr",round(D[k,mw][a:b].corr(D["frozen",mw][a:b]),2))
D.columns=[f"{a}_{b}MW" for a,b in D.columns]; D.round(1).to_csv(V.E.OUT+"results/versions_daily.csv")
# size against profit for each version
r=[]
for k,q in S.items():
    for mw in (1,5,10,15,20,30,40,50):
        for (a,b),n in zip(V.P,("2023-25","2026 used")): x=V.E.desk.score(V.E.daily(V.pnl(H,q,mw),a,b),start=a,end=b); r.append((k,n,mw,round(x["net_per_mwh"],2),round(x["net"]/len(pd.date_range(a,b))*365.25),round(x["t"],2),round(x["sharpe"],2)))
r=pd.DataFrame(r,columns=["version","period","mw","net_per_mwh","net_per_year","t","sharpe"]); r.to_csv(V.E.OUT+"results/versions_size.csv",index=False); print(r[r.mw.isin([10,20,30])].to_string())
