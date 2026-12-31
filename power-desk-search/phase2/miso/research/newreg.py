import re,sys; sys.path.insert(0,'/home/user/power-strategies/power-desk-search/phase2/miso'); import strategy as S,numpy as np,pandas as pd
O='/home/user/desk/phase2/miso/'; src=open(O+'src/depth.py').read(); exec(src[src.index('L=dict(West'):src.index('reg=np.array')]); z=np.load(O+'w/once_used_2025_26.npz'); W=z['W']; i=z['i']; D=pd.DatetimeIndex(z['dates']); nd=z['nodes'].astype(str); st=np.load(O+'ddnew/status.npz'); fi=st['fill'][pd.DatetimeIndex(st['dates']).get_indexer(D[i])]; sj=pd.Index(st['nodes'].astype(str)).get_indexer(nd)
ar=[x.split('.')[0].replace('_','')[:4] for x in nd]; reg=np.array([next((k for k,v in L.items() if any(a==x[:len(a)] for a in v)),'Other') for x in ar]); R=[]
for u,t in enumerate(D[i]):
    f=f'/home/user/desk/miso/data/days/{t:%Y%m%d}.npz'
    try: q=np.load(f)
    except FileNotFoundError: continue
    s=pd.DataFrame(q['sp'],index=q['nodes'].astype(str)).reindex(nd).values; w=W[u]*np.where(sj[:,None]>=0,fi[u][sj],1)*np.isfinite(s)*np.array([7,5,6,6]); g=w*np.nan_to_num(s); R.append(pd.DataFrame(dict(y=t.year,region=reg,g=g.sum(1),m=np.abs(w).sum(1))).groupby(['y','region'],as_index=False).sum())
r=pd.concat(R).groupby(['region','y']).sum(); r['net']=r.g-.25*r.m; r['net_per_mwh']=r.net/r.m; r=r.rename(columns=dict(g='gross',m='mwh')).round(2); r.to_csv('/home/user/power-strategies/power-desk-search/phase2/miso/results/used_2025_26_by_region.csv'); print(r.to_string())
