import pandas as pd,numpy as np,sys
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common')
from desk import nw_t
import statsmodels.api as sm
z=pd.read_parquet('px/feat.parquet'); z=z[(z.days==1)&z.rt.notna()].copy()
print('A. RT-DA on ICE-DA')
for h in ['mass','pjmw','indy','sp15','np15']:
    q=z[z.h==h].sort_values('d0'); s=q.da.clip(lower=15)
    r=sm.OLS(((q.rt-q.da)/s).clip(-1,1),sm.add_constant(((q.avg-q.da)/s).clip(-.5,.5).rename('x'))).fit(cov_type='HAC',cov_kwds={'maxlags':5}); print(h,len(q),'b',round(r.params['x'],3),'t',round(r.tvalues['x'],2),'const',round(r.params['const'],3),round(r.tvalues['const'],2))
print('B. curves: INC above ICE+c, DEC below ICE-c, conservative refs hi/lo')
for h in ['mass','pjmw','indy','sp15','np15']:
    q=z[z.h==h].sort_values('d0')
    for c in [0,1,2,4]:
        for ref in ['avg','hilo']:
            up=q.avg if ref=='avg' else q.hi; dn=q.avg if ref=='avg' else q.lo
            i=(q.da>up+c); d=(q.da<dn-c); pi=(q.da-q.rt).where(i,0); pd_=(q.rt-q.da).where(d,0)
            print(h,c,ref,'INC',i.sum(),pi[i].mean().round(2),nw_t(pi).round(2),'DEC',d.sum(),pd_[d].mean().round(2),nw_t(pd_).round(2),'both t',nw_t(pi+pd_).round(2))
