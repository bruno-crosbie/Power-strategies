import pandas as pd,numpy as np,sys
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common')
from desk import nw_t
j=pd.read_parquet('px/caiso_h.parquet'); N=[1,2,3,4,5,6,23,24]
q=j[j.he.isin(N)]; q=q.assign(both=(q.sp15_s+q.np15_s)/2)
g=q.groupby('d')[['sp15_s','np15_s','both']].mean(); 
for c in g: 
    for k in [0,.3,.5,.8,1.0]: 
        s=g[c]-k; print(c,k,'t',round(nw_t(s),2),{y:(round(v.mean(),2),round(nw_t(v),1)) for y,v in s.groupby(s.index.year)}, 'exbest5',round((s.sum()-s.nlargest(5).sum())/len(s),2)) if k in(0,.5,1.) else 0
s=g.both; print('2yr windows',[(a,round(nw_t(s[a:b]-.5),2)) for a,b in [('2020-09','2022-09'),('2021','2022'),('2022','2023'),('2023','2024')]])
print(g.both.groupby([g.index.year,g.index.quarter]).agg(['mean','std','min','max']).round(2).to_string())
print(g.both.groupby(g.index.dayofweek).mean().round(2).to_dict(), g.both.autocorr(1), g.sp15_s.corr(g.np15_s))
