# extra ensembles for the trials: python var.py years name [name ...]
import sys,time; sys.path.insert(0,'/home/user/desk/phase2/miso/src'); from tr import *
ys=[int(y) for y in sys.argv[1].split(',')]; P=panel(); ok0=P.ok.copy(); M=S.MEMBERS
def back_any(x,win,lag): return recent(x,win,lag)
def okv(n):
    if n=='nomask': return np.ones_like(ok0)
    if n=='hub': return ok0&np.isin(types,['Hub','Loadzone','Interface'])
    if n=='gen': return ok0&~np.isin(types,['Hub','Loadzone','Interface'])
    v=np.nan_to_num(P.V.astype('float32').mean(2)); c=np.concatenate([np.zeros((1,N)),np.cumsum(v,0,dtype='float64')]); h=np.r_[0,np.cumsum(P.hv)]; t=np.arange(T); e=np.maximum(t-94,0); b=np.maximum(e-90,0); m=(c[e]-c[b])/np.maximum(h[e]-h[b],1)[:,None]; known=(h[e]-h[b]>=30)[:,None]
    if n=='follow5': return ok0&(~known|(m>=5))
    if n=='follow20': return ok0&(~known|(m>=20))
    if n=='strict': return np.where(known,m>0,ok0)            # public bids only, 95 days old
V=dict(nomask=('nomask',M,{}),mask=('mask',M,{}),hub=('hub',[(B,L,h,min(k,120)) for B,L,h,k in M],{}),follow5=('follow5',M,{}),follow20=('follow20',M,{}),strict=('strict',M,{}),
 fast=('mask',[(1,20,1e9,120),(1,30,1e9,120),(4,30,1e9,300)],{}),slow=('mask',[(1,270,1e9,120),(1,365,1e9,120),(4,365,1e9,300)],{}),
 more=('mask',[(B,L,h,k*2) for B,L,h,k in M],{}),few=('mask',[(B,L,h,k//2) for B,L,h,k in M],{}),lam3=('mask',M,dict(lam=.1)),lag8=('mask',M,dict(lag=8)),lag10=('mask',M,dict(lag=10)),lag14=('mask',M,dict(lag=14)))
for n in sys.argv[2:]:
    o,mm,kw=V[n]; P.ok=ok0 if o=='mask' else okv(o)
    for y in ys:
        f=O+f'w/{n}_A_{y}.npy'
        if os.path.exists(f): continue
        t0=time.time(); a=P.at(f'{y}-01-01'); b=P.at(f'{y}-12-31')+1; np.save(f,np.stack([S._ensemble(P,a,b,members=[m],**kw) for m in mm]).astype('float16')); print(n,y,'nodes ok',int(P.ok[a:b].sum(1).mean()),round(time.time()-t0),flush=True)
