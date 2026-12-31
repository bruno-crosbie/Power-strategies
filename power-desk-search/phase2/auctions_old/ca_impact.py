"""California own impact from public bids (September 2022 to December 2024). Replaces the first try in ca_tests.py impact.
Every cleared bid MW is worth (bid price - clearing price of its path) more than it paid. Our extra MW push out the cheapest competing MW first and pay the price of the last one.
Competing = same path ('same path'), or any path whose source and sink both cleared within max($5, 2% of our price) of ours ('like paths').
The public file has no buy/sell flag: bid MW on a path are scaled down to the MW awarded there, which removes offers to sell. No competing award: $5 + 5% of price, times size."""
import numpy as np, pandas as pd, ca_base as C, sys
S,desk,W=C.S,C.desk,C.W; s=S.Store(C.D); x=pd.read_parquet(f"{W}/ca_base.parquet"); f=x[x.fill&(x.q<=202412)].copy(); SC=(.1,.25,.5,1,2,3,5,10); n=lambda k:k.astype(str); out={}; chk=[]
for q,g in f.groupby("q"):
    b=pd.read_parquet(f"{W}/bids/{q}.parquet"); b["tou"]=np.where(b.TIME_OF_USE.str.upper().str.startswith("ON"),"ON","OFF"); b=b.sort_values(["tou","PSEUDO_CRR_BIDID","SEGMENT_ID"])
    for t in S.TOU:
        P=s.prices(q)[t]; P=pd.Series(P.values,n(P.index.to_series()).values); P=P[~P.index.duplicated()]; k=b[b.tou==t]; ps,pt=P.reindex(k.SOURCE_MRID).values,P.reindex(k.SINK_MRID).values; c=pt-ps
        i=k.PSEUDO_CRR_BIDID.values; p=k.CRR_PRICE.values.astype(float); m=k.CRR_QUANTITY.values.astype(float); same=np.r_[False,i[1:]==i[:-1]]; j=np.where(same&np.isfinite(c)&(np.abs(c)<3e4))[0]; j=j[m[j]>m[j-1]]
        hi,lo,dq=p[j-1],np.minimum(p[j],p[j-1]),m[j]-m[j-1]; N=8; fr=(np.arange(N)+.5)/N; pr=hi[:,None]+(lo-hi)[:,None]*fr; sp=pr-c[j][:,None]; ok=sp>0; r,_=np.where(ok); sur=sp[ok]; mw=(np.repeat(dq[:,None]/N,N,1))[ok]; a,z=ps[j][r],pt[j][r]; key=(k.SOURCE_MRID.values[j]+"|"+k.SINK_MRID.values[j])[r]
        aw=s.awards(q,"Monthly"); aw=aw[(aw.CRR_TYPE=="AUC")&(aw.TIME_OF_USE==t)]; ak=aw.groupby(n(aw.SOURCE_APNODE_ID)+"|"+n(aw.SINK_APNODE_ID)).MW_AMOUNT.sum(); bk=pd.Series(mw,key).groupby(level=0).sum(); jj=pd.concat([ak,bk],axis=1).fillna(0); chk.append((q,t,ak.sum(),bk.sum(),jj.corr().iloc[0,1]))
        mw=mw*np.minimum(pd.Series(key).map(ak/bk).fillna(0).values,1); h0=mw>1e-6; sur,mw,a,z,key=sur[h0],mw[h0],a[h0],z[h0],key[h0]; o=np.argsort(sur); sur,mw,a,z,key=sur[o],mw[o],a[o],z[o],key[o]; G=pd.Series(np.arange(len(key)),key).groupby(level=0).indices if len(key) else {}
        for e in g[g.tou==t].itertuples():
            ks,kt=e.src,e.snk; tol=max(5.,.02*abs(e.price)); u=G.get(ks+"|"+kt,np.zeros(0,int)); v=np.where((np.abs(a-P.get(ks,np.nan))<=tol)&(np.abs(z-P.get(kt,np.nan))<=tol))[0]; rec={}
            for nm,h in (("same path",u),("like paths",v)):
                w=np.cumsum(mw[h]); rec[nm+" mw"]=w[-1] if len(w) else 0.
                rec[nm+" first"]=sur[h][0] if len(w) else np.nan
                for y in SC: l=np.searchsorted(w,y*e.mw-1e-9); rec[f"{nm} {y}"]=np.nan if not len(w) else sur[h][l] if l<len(w) else sur[h][-1]
            out[e.Index]=rec
    print(q,[round(float(v),2) if isinstance(v,float) else v for v in chk[-2]],flush=True)
o=pd.DataFrame(out).T; o.to_parquet(f"{W}/ca_impact2.parquet"); y=f.join(o); chk=pd.DataFrame(chk,columns=["q","tou","awarded","cleared_from_bids","corr"]); print(chk.describe().round(2).to_string()); fee=x[x.q<=202412].groupby("q").size()*S.BID_FEE; L=[]
for nm in ("same path","like paths"):
    print(nm,"orders with a competing award",(y[nm+" mw"]>0).mean().round(3),"our share of competing MW, median",(y.mw/(y[nm+" mw"]))[y[nm+" mw"]>0].median().round(4))
    for k in SC:
        for a in ("full gap to the next bid","rise beyond the cheapest competing bid"):
            u=y[f"{nm} {k}"]-(0 if a[0]=="f" else y[nm+" first"]); u=u.fillna(k*(5+.05*y.price.abs())); ok=y.price+u<=y.limit; r=np.where(ok,k*(y.payout-y.cut-y.paid)-k*y.mw*u-S.SERVICE*k*y.mwh,0.); m=pd.Series(r,y.q).groupby(level=0).sum()-fee
            L.append(dict(competing=nm,charge=a,scale=k,net=round(m.sum()),t=round(desk.nw_t(m,1),2),net_per_mwh=round(m.sum()/(k*y.mwh[ok].sum()),4),fills=int(ok.sum()),uplift_mean=round(float(u[ok].mean()),1),uplift_median=round(float(u[ok].median()),1),uplift_cost=round(k*float((y.mw*u)[ok].sum())))); print(*[L[-1][c] for c in ("competing","charge","scale","net","t","uplift_median","uplift_cost")],flush=True)
pd.DataFrame(L).to_csv("results/ca_size_bids.csv",index=False)
