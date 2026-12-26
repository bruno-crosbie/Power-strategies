import fit as F, pandas as pd, numpy as np, sys, glob
E=F.E; B=E.b.B; S=F.S; G=S.GRID
def final(H):
    H=H.copy(); f=pd.read_parquet(B+"sip_final.parquet").sipf.reindex(H.index); H["sip"]=f.where(H.sip.notna()); return H
def risk(H):
    e=(H.sip-H.da); bl=((H.hr+1)%24)//4; w=e.abs().clip(upper=3*H.da.rolling(168,min_periods=72).mean().clip(lower=20)).groupby([H.dd,bl]).mean().unstack(); s=w.rolling(120,min_periods=60).mean().shift(2); r=(s.rolling(365,min_periods=120).median()/s).clip(upper=1)
    mi=pd.MultiIndex.from_arrays([H.dd,bl]); return pd.Series(r.stack().reindex(mi).to_numpy(),H.index)
def volume(D,H,rk,lo=1.0,hi=4.0,mix=.5,tight=True):
    """Signed MW filled per MW of limit at the auction price that cleared. The whole curve is fixed before the auction."""
    at=D["aux"]; P=((D["A"]+D["B"])/2 if mix==.5 else D["A"])*at.lev.to_numpy()[:,None]
    qb=np.clip((np.minimum.accumulate(P,axis=1)-lo)/(hi-lo),0,1); qs=np.clip((np.minimum.accumulate(-P[:,::-1],axis=1)[:,::-1]-lo)/(hi-lo),0,1)
    da=H.da.reindex(D["ix"]); g=((da-at.p7)/at.lev).to_numpy(); ju=np.searchsorted(G,g-1e-9); jd=np.searchsorted(G,g+1e-9,side="right")-1; n=np.arange(len(g))
    b=np.where((ju<len(G))&np.isfinite(g),qb[n,np.clip(ju,0,len(G)-1)],0); s=np.where((jd>=0)&np.isfinite(g),qs[n,np.clip(jd,0,len(G)-1)],0)
    if tight: s=np.where(at.tight,0,s)
    return pd.Series(np.round((b-s)*rk.reindex(D["ix"]).fillna(0).to_numpy(),2),D["ix"])
_z=np.load(B+"impact.npz"); _sp=pd.concat([pd.read_parquet(p) for p in glob.glob("/home/user/desk/gb/final/sip_*.parquet")]).drop_duplicates("t",keep="last").set_index("t").niv
def pnl(H,q,mw=1,cost=.5,slope=0.0025):
    """daily profit of a volume series settled at H.sip, with own impact on the system price and on the auction"""
    G_=H.reindex(q.index); q=q.where(G_.sip.notna()&G_.da.notna(),0.0); w=np.zeros(len(q)); v=q.to_numpy()
    if mw>1:
        for off in (0,30):
            b=pd.cut(_sp.reindex(q.index+pd.Timedelta(minutes=off)),_z["bins"],labels=False).to_numpy()
            for k in range(12): m=(b==k)&(v!=0); w[m]+=np.interp(-v[m]*mw/2,_z["ks"],_z["M"][:,k])/2
    return pd.DataFrame({"dd":G_.dd,"q":q,"gross":(q*mw*(G_.sip-G_.da)).fillna(0)+w*v*mw-slope*(v*mw)**2*(mw>1),"cost":cost*q.abs()*mw,"mwh":q.abs()*mw})
P=(("2023-01-01","2025-12-31"),("2026-01-01","2026-12-23"))
def report(n,H,q,mws=(1,10),lg=True):
    out=[]
    for mw in mws:
        for s,e in P:
            if q.index[-1]<pd.Timestamp(s): continue
            r=E.show(f"{n} {mw}MW"+(" USED" if s>"2026" else ""),pnl(H,q,mw),s,e,"improved versions",lg); out.append(dict(version=n,mw=mw,period="2026 used" if s>"2026" else "2023-25",**{k:round(float(r[k]),2) for k in("mwh","net","net_per_mwh","t","sharpe","worst","max_drawdown")}))
    return out
