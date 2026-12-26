"""PLAN.md versions. V2: impact-aware size. V1: constraint state. Orders 2007-2026 are written to scratch; versions_score.py prints 2007-2024 only, and 2025-26 for the chosen version."""
import sys; sys.path[:0]=['/home/user/desk/phase2/newyork/src']; from common2 import *; import time
P2='/home/user/desk/phase2/newyork/'; dart,da,lf=E.data(d=P2+'final_fix'); X,F,nm=E.S.features(dart,da,lf); F=F.astype('float32'); t=time.time(); os.makedirs(P2+'v',exist_ok=True)
Q=np.load(P2+'qslope.npy'); key=(IDX.month.to_numpy()%12//3)*2+(IDX.dayofweek>=5).astype(int); q=Q[key].reshape(len(IDX),-1)
if sys.argv[1]=='V2': V={'frozen':{}}|{f'V2 slope x{m:g}, hurdle {h}x cost':dict(q=m*q,hurdle=float(h)) for m in(.5,1.,2.) for h in(1,2)}
else:
    import v1feat as vf
    L=E.S._lag(pd.Series(da.mean(1)).rolling(7,min_periods=1).mean().clip(lower=8).to_numpy()[:,None],1); L[0]=8
    lev=pd.Series(da.mean(1)).rolling(7,min_periods=1).mean().clip(lower=8).to_numpy(); r=X/lev[:,None]
    A=vf.groups_features(dart,da,lf,X); ex=dict(A); B={}
    for w in(.5,1.,2.): B[f'sim{w:g}']=ex[f'sim{w:g}']=np.nan_to_num(vf.sim_bias(r.astype('float32'),width=w)*L); print('sim',w,round(time.time()-t),flush=True)
    F=np.concatenate([F,np.stack([v.astype('float32') for v in ex.values()],2)],2); nm=nm+list(ex); del ex; print(len(nm),flush=True)
    V={'V1 a':dict(extra=nm[:17]+list(A))}|{f'V1 b, width {w[3:]}':dict(extra=nm[:17]+[w]) for w in B}|{f'V1 a+b, width {w[3:]}':dict(extra=nm[:17]+list(A)+[w]) for w in B}
for n,w in E.run(V,'2007-01-01','2026-12-23',dart,da,lf,F,nm,X,fast=True).items(): w.to_numpy('int8').tofile(P2+f'v/{n}.bin')
print('done',round(time.time()-t),flush=True)
