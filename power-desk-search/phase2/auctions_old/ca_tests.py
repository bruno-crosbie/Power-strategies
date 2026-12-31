"""California: payout-cut levels, rule parts removed, older awards, own impact from public bids, copied owners, whole market by owner.
Every version is on seen data and is logged in trials.csv as such."""
import pickle, sys, os, numpy as np, pandas as pd, ca_base as C
S,desk,D,W=C.S,C.desk,C.D,C.W; QS=C.QS; T=lambda m:round(float(desk.nw_t(np.asarray(m,float),1)),2)
s=pickle.load(open(f"{W}/store.pkl","rb")); x=pd.read_parquet(f"{W}/ca_base.parquet"); con=pd.read_parquet(f"{W}/ca_con.parquet"); log=[]
base=x.groupby("q")[["payout","cut","paid","cost","net"]].sum()
def row(n,m,**k):
    m=pd.Series(m).reindex(QS); r=dict(version=n,net=round(m.sum()),t=T(m.dropna()),net_2022_24=round(m[:28].sum()),t_2022_24=T(m[:28].dropna()),net_2025=round(m[28:40].sum()),net_2026=round(m[40:].sum()),t_2025_26=T(m[28:].dropna()),worst=round(m.min()),**k); print({a:b for a,b in r.items()},flush=True); return r
def cutm(fn): z=con.assign(c=fn(con.rate.values)*np.maximum(con.flow.values,0)); return z.groupby("q").c.sum()
which=sys.argv[1]
if which=="cut":
    L=[row("frozen (model cut x 1.10)",base.net,cut_share=round(base.cut.sum()/con[con.flow>0].flow.sum(),3))]
    for k in (0,.5,.8,1/1.1,1.25/1.1,1.4/1.1,1.6/1.1,2/1.1): c=cutm(lambda r:np.minimum(r*k,1)); L.append(row(f"model cut x {k*1.1:.2f}",base.payout-c-base.paid-base.cost,cut_share=round(c.sum()/con[con.flow>0].flow.sum(),3)))
    for k in (.2,.31,.4,.5): c=cutm(lambda r:np.full(len(r),k)); L.append(row(f"flat cut {k:.0%} in every month",base.payout-c-base.paid-base.cost,cut_share=k))
    m6=con.q.isin([202610,202611]); rate=(con[~m6&(con.q>=202601)&(con.flow>0)].assign(c=lambda z:z.rate*z.flow).groupby("q").apply(lambda z:z.c.sum()/z.flow.sum())); print("own cut share by month 2026",rate.round(2).to_dict())
    for k in (0,.2,.31,.4,.5,.6,.8): c=base.cut.copy(); 
    for k in (0,.2,.31,.4,.5,.6,.8):
        c=base.cut.copy(); z=con[m6&(con.flow>0)].groupby("q").flow.sum()*k; c.loc[z.index]=z; L.append(row(f"October and November 2026 cut {k:.0%} (no report yet)",base.payout-c-base.paid-base.cost,cut_share=np.nan))
    pd.DataFrame(L).to_csv("results/ca_payout_cut.csv",index=False); log=L[1:]
def awards(q,lag): i=s.awards(S.add(q,-lag),"Monthly"); return i
def book(q,lag=1,half="both",holders="trader",phi=S.PHI,lim=S.LIM,past=S.N_PAST,need=True):
    p=S.add(q,-1); i=awards(q,lag); P=s.prices(p)
    if i is None: return None
    load=set(i[i.CRR_TYPE.str.startswith(("LSE","LMT"))].OWNER_NAME); i=i[i.CRR_TYPE=="AUC"]; i=i[~i.OWNER_NAME.isin(load)] if holders=="trader" else i[i.OWNER_NAME.isin(load)] if holders=="load" else i
    w=i.rename(columns=dict(TIME_OF_USE="tou",SOURCE_APNODE_ID="src",SINK_APNODE_ID="snk",MW_AMOUNT="mw")).groupby(["tou","src","snk"],as_index=False).mw.sum(); w["p1"]=np.nan
    for t in S.TOU: k=w.tou==t; c=P[t].reindex(w.snk[k]).values-P[t].reindex(w.src[k]).values; c[np.abs(c)>3e4]=np.nan; w.loc[k,"p1"]=c/S.hours(p,t)
    w=w[w.p1.notna()].reset_index(drop=True); a0,a1=S.PHI,S.N_PAST; S.PHI,S.N_PAST=phi,past
    try: X=s.past(q,w)
    finally: S.PHI,S.N_PAST=a0,a1
    if len(X)<min(6,past): return None
    n=np.isfinite(X).sum(0); ok=n>=max(3,len(X)//2); w,X=w[ok].reset_index(drop=True),X[:,ok]; z=np.nanmean(X,0)/(np.nanstd(X,0)+S.SHRINK_Z); H=w.tou.map({t:S.hours(q,t) for t in S.TOU}).values; Y=np.nan_to_num(X)*H
    a=np.where(z>0,w.mw.values,0.) if need else w.mw.values.astype(float); a=a*S.NORM/a.sum(); V=[]
    if half in("both","one"): V.append(a)
    if half in("both","two"): V.append(S.solve(Y,w.mw.values*S.NORM/w.mw.sum()*S.CAP_X))
    mw=sum(v*min(3*S.VOL/2e5,S.VOL/max((Y@v).std(),1.)) for v in V)/len(V); w["mw"]=np.round(mw,3); w["limit"]=(w.p1+lim*(w.p1.abs()+.3))*H if lim<90 else 1e9
    return w[w.mw>=S.MIN_MW][["tou","src","snk","mw","limit"]].reset_index(drop=True)
if which=="parts":
    V=[("frozen (check)",{}),("first half only (paths that paid)",dict(half="one")),("second half only (mean-variance mix)",dict(half="two")),("no past-profit filter: copy every trader award",dict(half="one",need=False)),
       ("copy load-serving holders instead",dict(holders="load")),("copy every holder",dict(holders="all")),("no payout cut assumed in choosing",dict(phi=0.)),("six past months, not twelve",dict(past=6)),
       ("limit at last price",dict(lim=0.)),("no price limit",dict(lim=99)),("awards one month older",dict(lag=2)),("awards two months older",dict(lag=3))]
    L=[]
    for n,k in V:
        m={};mw={}
        for q in QS:
            try: w=book(q,**k)
            except (FileNotFoundError,TypeError,AttributeError): w=None
            if w is None: continue
            d,_=C.detail(s,q,w); m[q]=d.net.sum(); mw[q]=d.mwh.sum()
        L.append(row(n,m,months=len(m),net_per_mwh=round(sum(m.values())/sum(mw.values()),3))); pd.DataFrame(L).to_csv("results/ca_ablation.csv",index=False)
    log=L[1:]
if which=="who":
    R=[];O=[]
    for q in QS:
        z=s.month(q);P=s.prices(q);R0,o=s.cuts(q); i=s.awards(q,"Monthly"); load=set(i[i.CRR_TYPE.str.startswith(("LSE","LMT"))].OWNER_NAME); i=i[i.CRR_TYPE=="AUC"]
        for t in S.TOU:
            g=i[(i.TIME_OF_USE==t)&i.SOURCE_APNODE_ID.isin(z["ix"])&i.SINK_APNODE_ID.isin(z["ix"])]; c=P[t].reindex(g.SINK_APNODE_ID).values-P[t].reindex(g.SOURCE_APNODE_ID).values; ok=np.isfinite(c)&(np.abs(c)<3e4); g,c=g[ok],c[ok]
            ow=pd.Categorical(g.OWNER_NAME.astype(str)); J=np.zeros((len(ow.categories),z["n"]),"f4"); mw=g.MW_AMOUNT.values
            np.add.at(J,(ow.codes,g.SINK_APNODE_ID.map(z["ix"]).values.astype(int)),mw); np.add.at(J,(ow.codes,g.SOURCE_APNODE_ID.map(z["ix"]).values.astype(int)),-mw)
            pay=J@z["pay"+t]; F=(J@z["B"].T)*z["mu"+t]; cut=(np.maximum(F,0)*R0).sum(1)+o*np.maximum(pay-F.sum(1),0); paid=np.bincount(ow.codes,c*mw,len(ow.categories)); m=np.bincount(ow.codes,mw,len(ow.categories))
            O.append(pd.DataFrame(dict(q=q,tou=t,owner=ow.categories,load=[k in load for k in ow.categories],mw=m,payout=pay,cut=cut,paid=paid,abs_mu=np.abs(z["mu"+t]).sum(),active=(np.abs(z["mu"+t])>1).sum())))
        # owners whose awards we copied: our net split by their share of last month's MW on the path
        i=s.awards(S.add(q,-1),"Monthly"); l2=set(i[i.CRR_TYPE.str.startswith(("LSE","LMT"))].OWNER_NAME); i=i[(i.CRR_TYPE=="AUC")&~i.OWNER_NAME.isin(l2)].rename(columns=dict(TIME_OF_USE="tou",SOURCE_APNODE_ID="src",SINK_APNODE_ID="snk")).groupby(["tou","src","snk","OWNER_NAME"],as_index=False).MW_AMOUNT.sum(); i["sh"]=i.MW_AMOUNT/i.groupby(["tou","src","snk"]).MW_AMOUNT.transform("sum")
        R.append(x[x.q==q].merge(i,on=["tou","src","snk"]).assign(net=lambda z:z.net*z.sh,mw=lambda z:z.mw*z.sh*z.fill)[["q","OWNER_NAME","net","mw"]])
    O=pd.concat(O);O["net"]=O.payout-O.cut-O.paid;O["year"]=O.q//100; O.to_parquet(f"{W}/ca_owner.parquet"); R=pd.concat(R);R["year"]=R.q//100
    a=R.pivot_table(index="OWNER_NAME",columns="year",values="net",aggfunc="sum").fillna(0); a["net"]=a.sum(axis=1); a["mw_months"]=R.groupby("OWNER_NAME").mw.sum(); p=R.pivot_table(index="q",columns="OWNER_NAME",values="net",aggfunc="sum").reindex(QS).fillna(0); a["t"]=[T(p[k]) for k in a.index]; a.round(1).sort_values("net").to_csv("results/ca_copied_owners.csv"); print(a.round(0).sort_values("net").iloc[np.r_[0:4,-10:0]].to_string()); print("owners copied",len(a),"top 3 share",a.net.nlargest(3).sum()/a.net.sum())
    g=O.groupby(["load","year"])[["mw","payout","cut","paid","net"]].sum(); g["net_per_mw"]=g.net/g.mw; g.round(2).to_csv("results/ca_market_by_class_year.csv"); print(g.round(2).to_string()); m=O.pivot_table(index="q",columns="load",values="net",aggfunc="sum"); print("t market",{str(k):T(m[k]) for k in m}); m.round(0).to_csv("results/ca_market_monthly.csv"); print("corr of our net with trader net",np.corrcoef(base.net.reindex(m.index),m[False])[0,1].round(2))
if which=="impact":
    f=x[x.fill&(x.q<=202412)].copy(); b0=lambda k:k.str.replace("-APND","",regex=False); f["ks"],f["kt"]=b0(f.src),b0(f.snk); L=[]; U={}
    SC=(.25,.5,1,2,3,5,10); out=[]
    for q,g in f.groupby("q"):
        b=pd.read_parquet(f"{W}/bids/{q}.parquet"); b["tou"]=np.where(b.TIME_OF_USE.str.upper().str.startswith("ON"),"ON","OFF"); b["ks"],b["kt"]=b0(b.SOURCE_MRID),b0(b.SINK_MRID); key=set(zip(g.tou,g.ks,g.kt)); b=b[[k in key for k in zip(b.tou,b.ks,b.kt)]].sort_values(["PSEUDO_CRR_BIDID","SEGMENT_ID"])
        B={}
        for (t,a,c,i),h in b.groupby(["tou","ks","kt","PSEUDO_CRR_BIDID"],sort=False): B.setdefault((t,a,c),[]).append((h.CRR_PRICE.values.astype(float),h.CRR_QUANTITY.values.astype(float)))
        for r in g.itertuples():
            bs=B.get((r.tou,r.ks,r.kt),[]); dem=lambda p:sum(float(np.interp(-p,-pp[np.argsort(-pp,kind="stable")],qq[np.argsort(-pp,kind="stable")],left=0.)) for pp,qq in bs); d=dem(r.price+1e-6) if bs else 0.
            rec=dict(q=q,i=r.Index,n=len(bs),dem=d)
            for k in SC:
                if d<=1e-6: u=np.nan
                else:
                    want=d-k*r.mw; hi=max(pp.max() for pp,_ in bs)
                    if want<=0: u=max(hi-r.price,0.)
                    else:
                        lo,h2=r.price,hi
                        for _ in range(30):
                            md=(lo+h2)/2
                            if dem(md)>want: lo=md
                            else: h2=md
                        u=h2-r.price
                rec[f"u{k}"]=max(u,0.) if np.isfinite(u) else np.nan
            out.append(rec)
        print(q,len(g),flush=True)
    o=pd.DataFrame(out).set_index("i"); o.to_parquet(f"{W}/ca_impact.parquet"); y=f.join(o.drop(columns="q")); print("paths with a competing cleared bid",(o.dem>0).mean().round(3),"our MW / competing cleared MW, median",(y.mw/y.dem)[y.dem>0].median().round(3)); H=y.mwh/y.mw
    allc=x[x.q<=202412].groupby("q").size()*S.BID_FEE
    for k in SC:
        for nm,un in (("no uplift where nobody else bids",0.),("5% + $5 uplift per 1x size where nobody else bids",1.)):
            u=y[f"u{k}"].fillna(un*k*(5+.05*y.price.abs())); ok=y.price+u<=y.limit; n=np.where(ok,k*(y.payout-y.cut-y.paid)-k*y.mw*u-S.SERVICE*k*y.mwh,0.); m=pd.Series(n,y.q).groupby(level=0).sum()-allc; L.append(dict(scale=k,method=nm,net=round(m.sum()),t=T(m),net_per_mwh=round(m.sum()/(k*y.mwh[ok]).sum(),4),fills=int(ok.sum()),uplift_median=round(float(u.median()),1))); print(L[-1],flush=True)
    for nm,g in (("1%",.01),("2%",.02),("5%",.05),("10%",.1)): m=base.net[:28]-(y.price.abs()*g*y.mw).groupby(y.q).sum(); L.append(dict(scale=1,method=f"every price {nm} worse",net=round(m.sum()),t=T(m))); print(L[-1])
    pd.DataFrame(L).to_csv("results/ca_size_impact.csv",index=False); log=[dict(version=f"impact {l['method']} size {l['scale']}",net=l["net"],t=l["t"],t_2022_24=l["t"],t_2025_26="n/a") for l in L]
    k=y.groupby(pd.cut(y.mw/y.dem.where(y.dem>0),[0,.02,.05,.1,.25,.5,1,1e9])).net.agg(["size","sum"]); print(k)
with open("trials.csv","a") as t:
    for r in log: t.write(f'2026-12-26,CA,{which}: {r["version"].replace(",",";")},2022-09..2026-11,seen,{r["net"]},,{r["t"]},2022-24 t {r["t_2022_24"]}; 2025-26 t {r["t_2025_26"]}\n')
