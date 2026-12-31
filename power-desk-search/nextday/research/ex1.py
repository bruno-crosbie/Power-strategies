import pandas as pd,numpy as np,sys
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common')
from desk import nw_t
z=pd.read_parquet('px/join.parquet'); z['pda']=z.avg-z.da; z['prt']=z.avg-z.rt; z['y']=z.d0.dt.year; z['rel']=z.pda/z.avg.clip(lower=15)
def tab(q,k,v='pda'): 
    r=q.groupby(k,observed=True)[v].agg(['size','mean','median','std']); r['t']=r['mean']/r['std']*np.sqrt(r['size']); return r.round(2).to_string()
for h in ['mass','sp15','pjmw']:
    q=z[(z.h==h)&z.pda.notna()&(z.days<=2)].sort_values('td').copy()
    q['lag']=np.nan
    # last premium whose auction was posted before today: previous trade date
    for k in range(1,6): q[f'l{k}']=q.pda.shift(k)
    print('=====',h,'autocorr',[round(q.pda.clip(-20,20).autocorr(k),3) for k in range(1,8)])
    q['mon']=q.d0.dt.month; q['dow']=q.td.dt.dayofweek; q['ngap']=(q.d0-q.td).dt.days
    # overreaction: change vs prior ICE and prior DA
    q['jump']=q.avg-q.avg.shift(1); q['pda1']=q.pda.shift(1); q['jda']=q.avg-q.da.shift(1)
    for k in ['dow','mon','ngap','y']: print(tab(q,k))
    q['rng']=(q.hi-q.lo)/q.avg
    for k in ['pda1','jump','jda','rng','n','vol']:
        print(k); print(tab(q,pd.qcut(q[k],6,duplicates='drop')))
