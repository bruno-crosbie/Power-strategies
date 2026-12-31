import pandas as pd,numpy as np,sys
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common')
from desk import nw_t
ice=pd.read_parquet('ice.parquet'); ice=ice[(ice.days>=1)&(ice.days<=4)]
a=pd.read_parquet('px/isone_h.parquet').rename(columns={'date':'d'}); a=a.drop_duplicates(['d','he'],keep='last')
a=a[(a.he>=8)&(a.he<=23)].groupby('d').agg(da=('da','mean'),rt=('rt','mean'),n=('da','count')); a=a[a.n==16].drop(columns='n').assign(h='mass').reset_index()
e=pd.read_parquet('px/eia_h.parquet'); e['d']=e.t.dt.normalize(); e['he']=e.t.dt.hour+1
def pk(x,l,u):
    x=x[(x.he>=l)&(x.he<=u)]; g=x.groupby(['h','d','m']).p.agg(['mean','count']).reset_index(); g=g[g['count']==16]
    return g.pivot(index=['h','d'],columns='m',values='mean').reset_index()
b=pk(e[e.h.isin(['pjmw','indy','mass'])],8,23); b=b[(b.h!='mass')|(b.d>='2024-01-01')]
c=pk(e[e.h.isin(['sp15','np15'])],7,22)
p=pd.concat([a,b,c]).drop_duplicates(['h','d']); p.to_parquet('px/peak.parquet')
rows=[]
for r in ice.itertuples():
    for k in range(r.days):
        rows.append((r.Index,r.h,r.d0+pd.Timedelta(days=k)))
x=pd.DataFrame(rows,columns=['i','h','d']).merge(p,on=['h','d'],how='left')
g=x.groupby('i').agg(da=('da',lambda s:s.mean(skipna=False)),rt=('rt',lambda s:s.mean(skipna=False)))
z=ice.join(g); z.to_parquet('px/join.parquet')
z['y']=z.d0.dt.year; z['pda']=z.avg-z.da; z['prt']=z.avg-z.rt; z['cv']=z.rt-z.da
for h in ['mass','pjmw','indy','sp15','np15']:
    q=z[(z.h==h)&z.da.notna()]
    print(h); print(q.groupby('y').apply(lambda s:pd.Series(dict(n=len(s),ice=s.avg.mean(),pda=s.pda.mean(),med=s.pda.median(),t=nw_t(s.pda),win=(s.pda>0).mean(),prt=s.prt.mean(),trt=nw_t(s.prt.dropna()),sd=s.pda.std(),absm=(s.pda.abs()).median()))).round(2).to_string())
