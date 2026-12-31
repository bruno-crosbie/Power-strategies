import pandas as pd,numpy as np,sys
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common')
from desk import nw_t
z=pd.read_parquet('px/feat.parquet'); ny=pd.read_parquet('px/ny.parquet'); pk=pd.read_parquet('px/peak.parquet')
q=z[(z.h=='mass')&(z.days==1)].drop_duplicates('d0').set_index('d0').sort_index()
m=pk[pk.h=='mass'].set_index('d').da
n=ny[['NPX','CAPITL','HUD VL','N.Y.C.','WEST']].copy(); 
b=pd.concat([m.rename('da'),n],axis=1).dropna(); b=b[b.index.dayofweek<5]
# fair = NPX + trailing 10-day mean (DA_mass - NPX) known through trade day
sp=(b.da-b.NPX); r=sp.rolling(10).mean()
q['npx']=b.NPX.reindex(q.index); q['cap']=b.CAPITL.reindex(q.index)
i=b.index.searchsorted(q.td.values,side='right')-1; q['sp10']=r.values[i]; q['spc']=(b.da-b.CAPITL).rolling(10).mean().values[i]
q['f']=q.npx+q.sp10; q['fc']=q.cap+q.spc
q=q.dropna(subset=['f']); q['e']=q.f-q.avg; q['ec']=q.fc-q.avg; q['out']=q.da-q.avg
import statsmodels.api as sm
print('corr da: ice',np.corrcoef(q.da,q.avg)[0,1],'npx',np.corrcoef(q.da,q.npx)[0,1],'rmse',(q.da-q.avg).std(),(q.da-q.f).std())
for nme,s in [('all',q),('03-12',q[q.y<=2012]),('13-19',q[(q.y>2012)&(q.y<2020)]),('20-24',q[q.y>=2020])]:
    print(nme,len(s),sm.OLS(s.out.clip(-20,20),sm.add_constant(s[['e','ec']].clip(-20,20))).fit(cov_type='HAC',cov_kwds={'maxlags':5}).summary2().tables[1].round(3).to_string())
g=q.groupby(pd.cut(q.e,[-999,-10,-5,-2.5,-1,1,2.5,5,10,999])).out.agg(['size','mean','median','std']); g['t']=g['mean']/g['std']*np.sqrt(g['size']); print(g.round(2))
# conservative fills at hi/lo
for k in [0,1,2,4]:
    L=q.f>q.hi+k; S=q.f<q.lo-k
    pn=np.where(L,q.da-q.hi,np.where(S,q.lo-q.da,0)); a=pd.Series(pn,index=q.index); av=pd.Series(np.where(L,q.da-q.avg,np.where(S,q.avg-q.da,0)),index=q.index)
    print(k,(L|S).sum(),'worst fill',a[L|S].mean().round(2),nw_t(a).round(2),'avg fill',av[L|S].mean().round(2),nw_t(av).round(2), a.groupby(q.y).mean().round(2).to_dict())
q.to_parquet('px/mass_ny.parquet')
