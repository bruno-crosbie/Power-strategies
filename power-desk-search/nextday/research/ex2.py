import pandas as pd,numpy as np,sys
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common')
from desk import nw_t
z=pd.read_parquet('px/join.parquet'); p=pd.read_parquet('px/peak.parquet')
z=z[z.da.notna()&z.days.between(1,2)&(z.td<=z.d0)].sort_values(['h','td'])
# DA already posted before trade day t: auctions for delivery <= t (posted t-1 afternoon). 5-workday mean and last weekday
out=[]
for h,q in z.groupby('h'):
    s=p[p.h==h].set_index('d').da.dropna(); wk=s[s.index.dayofweek<5]
    i=wk.index.searchsorted(q.td.values,side='right')-1   # last weekday with d<=td
    q=q.copy(); q['da1']=np.where(i>=0,wk.values[np.maximum(i,0)],np.nan); q['age']=(q.td-wk.index[np.maximum(i,0)]).dt.days
    m5=wk.rolling(5).mean(); q['m5']=m5.values[np.maximum(i,0)]
    out.append(q[(i>=5)&(q.age<=4)])
z=pd.concat(out); z['pda']=z.avg-z.da; z['j']=z.avg/z.da1-1; z['y']=z.d0.dt.year; z['r']=z.pda/z.avg
z['lj']=z.lo/z.da1-1; z['hj']=z.hi/z.da1-1
z.to_parquet('px/feat.parquet')
B=[-9,-.3,-.15,-.05,.05,.15,.3,9]
for h in ['mass','pjmw','sp15','np15','indy']:
    q=z[z.h==h]; print(h,len(q))
    for v in ['pda','r']:
        g=q.groupby(pd.cut(q.j,B),observed=True)[v].agg(['size','mean','median','std']); g['t']=g['mean']/g['std']*np.sqrt(g['size']); print(g.round(3).to_string())
q=z[(z.j>.1)]
print(q.pivot_table(index='y',columns='h',values='pda',aggfunc=['size','mean','median']).round(2).to_string())
