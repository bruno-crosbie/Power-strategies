import sys; sys.path.insert(0,'/home/user/power-strategies/power-desk-search/phase2/miso'); import numpy as np,pandas as pd,glob
O='/home/user/desk/phase2/miso/'
for k in('da','rt'):
    for y in(2023,2024,2025,2026):
        f=sorted(glob.glob(O+f'cons/{k}_{y}*')); d=pd.concat([pd.read_parquet(x) for x in f]); print(k,y,'rows',len(d),'days',d.date.nunique(),'no id',round(float((d.cid<=0).mean()),3),'sum mu/day',round(float(d.mu.sum()/d.date.nunique())),'min',round(float(d.mu.min())),'dates outside month',int((pd.to_datetime(d.date).dt.year!=y).sum()),'keys/day',round(d.groupby('date').cid.nunique().mean(),1))
P='/home/user/power-strategies/power-desk-search/phase2/miso/results/'; d=pd.read_csv(P+'daily_used_2025_26.csv',index_col=0,parse_dates=True); print(d.net.nsmallest(8).to_dict()); print((d.net.resample('QS').sum()/1e3).round().tolist())
z=np.load(O+'w/once_used_2025_26.npz'); W=z['W']; i=z['i']; D=pd.DatetimeIndex(z['dates']); nd=z['nodes'].astype(str)
for t in d.net.nsmallest(4).index:
    q=np.load(f'/home/user/desk/miso/data/days/{t:%Y%m%d}.npz'); s=pd.DataFrame(q['sp'],index=q['nodes'].astype(str)).reindex(nd).fillna(0).values; u=np.where(D[i]==t)[0][0]; g=W[u]*np.array([7,5,6,6])*s; n=g.sum(1); o=np.argsort(n)[:4]; print(t.date(),'blocks',g.sum(0).round(-2).tolist(),[(nd[k],round(float(n[k])),W[u,k].round(1).tolist(),s[k].round().tolist()) for k in o[:3]],'range sp',s.min().round(),s.max().round())
