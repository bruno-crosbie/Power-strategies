import engine as E, fit as F, pandas as pd, numpy as np
B=E.b.B; R=E.OUT+"results/"; d=pd.read_parquet(B+"stack_px.parquet"); X=np.array([float(c[1:]) for c in d if c.startswith("x")]); P=d[[c for c in d if c.startswith("x")]].to_numpy(float); ok=((d.x0-d.sip).abs()<1).to_numpy(); d=d[ok]; P=P[ok]
bins=[-9999,-300,-200,-100,-50,-25,0,25,50,100,200,300,9999]; bk=pd.cut(d.niv,bins,labels=False).to_numpy()
def imp(sh): return np.array([np.interp(sh,X[~np.isnan(p)],p[~np.isnan(p)]) for p in P])-d.x0.to_numpy()
MW=(1,2,5,8,10,15,20,25,30,40,50); T={}
rows=[]
for s in np.unique([m*k*z/2 for m in MW for k in (-1,1) for z in (0.25,.5,.75,1.0)]): i=imp(s); T[s]=np.array([i[bk==b].mean() for b in range(12)])
ks=np.array(sorted(T)); M=np.array([T[k] for k in ks])          # shift x bin
np.savez(B+"impact.npz",ks=ks,M=M,bins=bins)
pd.DataFrame(np.array([T[s] for s in (-25,-10,-5,-2.5,2.5,5,10,25)]).T.round(2),columns=["buy 50 MW","buy 20 MW","buy 10 MW","buy 5 MW","sell 5 MW","sell 10 MW","sell 20 MW","sell 50 MW"],index=pd.IntervalIndex.from_breaks(bins).astype(str)).rename_axis("net_imbalance_MWh").to_csv(R+"impact_by_regime.csv")
print(pd.read_csv(R+"impact_by_regime.csv").to_string())
# half-hour NIV for the population
import glob
sp=pd.concat([pd.read_parquet(p) for p in glob.glob("/home/user/desk/gb/final/sip_*.parquet")]).drop_duplicates("t",keep="last").set_index("t").niv
H=pd.read_parquet(B+"H_all.parquet"); o=F.make(F.load("base")); h=E.hourly(H,o); b0=pd.cut(sp.reindex(h.index),bins,labels=False); b1=pd.cut(sp.reindex(h.index+pd.Timedelta(minutes=30)),bins,labels=False).to_numpy(); b0=b0.to_numpy()
slope=float(open(B+"da_slope.txt").read()) if __import__("os").path.exists(B+"da_slope.txt") else 0.004
q=h.q.to_numpy()
for mw in MW:
    sh=-q*mw/2; w=np.zeros(len(q))
    for b in (b0,b1):
        for k in range(12):
            m=(b==k)&(q!=0); w[m]+=np.interp(sh[m],ks,M[:,k])/2
    own=w*q*mw; auc=-slope*(np.abs(q)*mw)**2           # auction moved against the order by the slope for every MW
    g=h.assign(gross=h.gross*mw+own+auc,cost=h.cost*mw,mwh=h.mwh*mw)
    for (s,e),n in ((("2023-01-01","2025-12-31"),"2023-25"),(("2026-01-01","2026-12-23"),"2026 used")):
        r=E.desk.score(E.daily(g,s,e),start=s,end=e); y=len(pd.date_range(s,e))/365.25; a=(h.dd>=s)&(h.dd<=e)
        rows.append(dict(period=n,mw=mw,cashout_impact=round(-(own[a].sum())/(r["mwh"]),2),auction_impact=round(-auc[a].sum()/r["mwh"],2),net_per_mwh=round(r["net_per_mwh"],2),net_per_year=round(r["net"]/y),t=round(r["t"],2),sharpe=round(r["sharpe"],2),worst_day=round(r["worst"]),drawdown=round(r["max_drawdown"])))
r=pd.DataFrame(rows); print(r.to_string()); r.to_csv(R+"size_profit.csv",index=False)
