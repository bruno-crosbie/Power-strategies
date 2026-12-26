"""Same model as strategy.orders, but keeps the expected gain at every grid price so that thresholds, sizes and model parts can be compared without refitting."""
import engine as E, pandas as pd, numpy as np, pickle, os, sys, warnings
warnings.filterwarnings("ignore")
S=E.S; G=S.GRID
def fit(H,start,end,drop=(),train=1500,refit=1,gbm=True,feat=None,extra=None,target=None):
    X,aux=(feat or S.features_a)(H)
    if extra is not None: X=X.join(extra)
    drop=[c for c in drop if c in X]; useP="p" not in drop
    Xp=S._with_price(X,aux,H.da).drop(columns=drop); X=X.drop(columns=drop)
    T0=H.sip if target is None else target; y={"sip":(T0-H.da)/aux.lev,"bl":((T0+H.mid)/2-H.da)/aux.lev}
    known=X.drop(columns=["p","pk_p"],errors="ignore").notna().all(axis=1)&aux[["lev","p7"]].notna().all(axis=1)
    out=[]; R=T=None
    for n,m in enumerate(pd.date_range(pd.Timestamp(start).replace(day=1),end,freq="MS")):
        tr=known&y["bl"].notna()&(H.dd<m-pd.Timedelta(days=2))&(H.dd>=m-pd.Timedelta(days=train))
        te=known&(H.dd>=max(m,pd.Timestamp(start)))&(H.dd<m+pd.offsets.MonthBegin(1))&(H.dd<=pd.Timestamp(end))
        if not te.any(): continue
        if n%refit==0 or R is None:
            R=[S._Ridge().fit(Xp[tr],y[k][tr].clip(-1,1).to_numpy()) for k in ("sip","bl")]; T=S._gbm(Xp[tr],y["bl"][tr].clip(-1,1).to_numpy()) if gbm else []
        Xt,at=X[te],aux[te]; A=np.empty((te.sum(),len(G)),"float32"); B=np.empty_like(A)
        for j,g in enumerate(G):
            Z=Xt
            if useP: Z=Xt.copy(); Z["p"],Z["pk_p"]=g,g*at.pk
            A[:,j]=np.mean([k.predict(Z) for k in R],axis=0); B[:,j]=np.mean([k.predict(Z) for k in T],axis=0) if T else np.nan
        out.append((Xt.index,A,B)); print(m.date(),end=" ",flush=True)
    ix=out[0][0].append([o[0] for o in out[1:]]); print()
    return dict(ix=ix,A=np.concatenate([o[1] for o in out]),B=np.concatenate([o[2] for o in out]),aux=aux.loc[ix],dd=H.dd.loc[ix])
def make(F,th=2.0,mix=0.5,tight=True,size=True,sell_th=None):
    at=F["aux"]; P=(F["A"] if mix==0 else F["B"] if mix==1 else (F["A"]+F["B"])/2)*at.lev.to_numpy()[:,None]; sth=th if sell_th is None else sell_th
    th=np.asarray(th,float); th=th[:,None] if th.ndim else th
    buy=np.minimum.accumulate(P,axis=1)>th; sell=np.minimum.accumulate(-P[:,::-1],axis=1)[:,::-1]>sth
    nb,ns=buy.sum(1),sell.sum(1); price=lambda j:at.p7.to_numpy()+G[np.clip(j,0,len(G)-1)]*at.lev.to_numpy()
    o=pd.DataFrame({"dd":F["dd"],"size":at["size"].round(2) if size else 1.0,"p_buy":np.where(nb>0,price(nb-1),np.nan),"p_sell":np.where(ns>0,price(len(G)-ns),np.nan)},index=F["ix"])
    if tight: o.loc[at.tight,"p_sell"]=np.nan
    return o
def save(F,n): pickle.dump(F,open(E.b.B+f"fit/{n}.pkl","wb"))
def load(n): return pickle.load(open(E.b.B+f"fit/{n}.pkl","rb"))
os.makedirs(E.b.B+"fit",exist_ok=True)
