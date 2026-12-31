import pandas as pd,numpy as np,sys
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common')
from desk import nw_t
z=pd.read_parquet('px/feat.parquet'); z=z[z.da1>5]
print('C. sell limit X=da1*(1+a): fill max(X,lo) if hi>X; net after cost'); 
cost={'mass':.25,'sp15':.25,'np15':.4,'pjmw':1.25}
for h in ['mass','sp15','np15','pjmw']:
    q=z[z.h==h].sort_values('td')
    for a in [-.5,0,.05,.1,.2,.3]:
        X=q.da1*(1+a); f=q.hi>X+.01; w=(np.maximum(X,q.lo)-q.da-cost[h]).where(f,0); 
        P=np.where(q.lo>X,q.avg,X); v=(P-q.da-cost[h]); v=pd.Series(v,index=q.index).where(f,0)
        L=q.da1*(1-a); fb=q.lo<L-.01; b=(q.da-np.minimum(L,q.hi)-cost[h]).where(fb,0)
        print(h,a,'sell n',f.sum(),'worst',w[f].mean().round(2),nw_t(w).round(2),'vwap',v[f].mean().round(2),nw_t(v).round(2),'| buy n',fb.sum(),b[fb].mean().round(2),nw_t(b).round(2))
