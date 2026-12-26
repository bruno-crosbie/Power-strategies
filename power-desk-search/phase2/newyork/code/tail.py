from common2 import *
C=comp(); W=wbase().reshape(-1,11,24); con=pd.read_parquet; Zs=Z
f=lambda k:np.nan_to_num(C[k]).reshape(-1,11,24).astype(float)
P,G,L=f('dap')-f('rtp'),-(f('dacong')-f('rtcong')),f('daloss')-f('rtloss')
n=pd.Series((W*P-fees(W)).sum((1,2)),index=IDX)
def lod(k,m):
    p=D+f'{k}/{m:%Y%m}.parquet'; 
    if not os.path.exists(p): return None
    x=pd.read_parquet(p); x['d']=x.ts.dt.normalize(); return x
def describe(d):
    k=IDX.get_loc(d); g=W[k]*P[k]; h=g.sum(0); hh=np.argsort(-np.abs(h))[:4]; z=g.sum(1)
    out=[]
    for s in('dacon','rtcon'):
        x=lod(s,d); 
        if x is None: out.append(''); continue
        x=x[x.d==d]; q=x.assign(a=x.mu.astype(float)/24).groupby('fac').a.sum(); q=q[q.abs().sort_values(ascending=False).index][:3]; out.append('; '.join(f'{a} {b:.0f}' for a,b in q.items()))
    return dict(date=str(d.date()),net=round(n[d]),cong=round((W[k]*G[k]).sum()),loss=round((W[k]*L[k]).sum()),hours=' '.join(f'h{a}:{h[a]/1e3:.0f}k' for a in hh),west_net_mw=round(float(W[k][:5].sum(0).mean()),0),da_constraints=out[0],rt_constraints=out[1])
R=[]
for lab,s in(('worst 2004-26',n['2004':].nsmallest(20)),('worst 2025-26',n['2025':].nsmallest(20)),('best 2025-26',n['2025':].nlargest(12))):
    for d in s.index: R.append(dict(list=lab,**describe(d)))
R=pd.DataFrame(R); R.to_csv(OUT+'tail_days.csv',index=False); pd.set_option('display.width',300,'display.max_colwidth',110); print(R.to_string())
