import pandas as pd,numpy as np,sys
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common')
from desk import nw_t
z=pd.read_parquet('px/join.parquet'); z=z[z.days.between(1,2)&(z.td<=z.d0)&((z.d0-z.td).dt.days<=5)].drop_duplicates(['h','td'],keep='first')
f=pd.read_parquet('px/caiso_h.parquet').reset_index(); f=f[f.he.between(7,22)]; g=f.groupby('d')[['sp15','np15']].agg(['mean','count']); 
def fm(h,a,b):
    v=[g[(h,'mean')].get(t,np.nan) if g[(h,'count')].get(t,0)==16 else np.nan for t in pd.date_range(a,b)]; return np.mean(v)
legs={}
def leg(n,h,settle,cost,extra=None):
    q=z[z.h==h].copy()
    s=q[settle] if extra is None else extra(q)
    q['pl']=q.avg-s-cost; q=q.dropna(subset=['pl']).set_index('td').sort_index()
    # size: 1/ (trailing 60-trade std, known: settlements lag 3 trades), floor
    v=q.pl.rolling(60,min_periods=20).std().shift(3).clip(lower=2); legs[n]=(q.pl/v)
    r=q.pl; print(n,len(r),'net/MWh',round(r.mean(),2),'t',round(nw_t(r),2),'| scaled t',round(nw_t(legs[n].dropna()),2),{y:(round(x.mean(),2),round(nw_t(x),1)) for y,x in legs[n].dropna().groupby(legs[n].dropna().index.year) if len(x)>10 and y>=2018})
leg('pjm_rt','pjmw','rt',.25); leg('pjm_da','pjmw','da',1.25)
leg('mass_da','mass','da',.25); leg('mass_rt','mass','rt',.85)
leg('sp_da','sp15','da',.25); leg('np_da','np15','da',.4)
leg('sp_fmm','sp15','da',.6,lambda q:pd.Series([fm('sp15',a,b) for a,b in zip(q.d0,q.d1)],index=q.index))
leg('indy_rt','indy','rt',.5)
D=pd.DataFrame(legs)
D=D[D.index>='2020-10-01']; ix=pd.date_range(D.index.min(),D.index.max()); D=D.reindex(ix)
print(D.corr().round(2).to_string())
for n,c in {'A':['pjm_rt','mass_da','sp_da','np_da'],'B':['pjm_rt','sp_da','np_da'],'C':['pjm_rt','mass_rt','sp_da','np_da'],'D':['pjm_rt','mass_rt','sp_da'],'E':['pjm_rt','sp_da'],'F':['pjm_rt','mass_rt','sp_fmm'],'G':['pjm_rt','mass_rt','sp_da','np_da','indy_rt'],'H':['pjm_da','mass_da','sp_da','np_da']}.items():
    s=D[c].fillna(0).sum(axis=1); print(n,c,'t',round(nw_t(s),2),{y:round(nw_t(x),2) for y,x in s.groupby(s.index.year)},'23-24',round(nw_t(s['2023':]),2),'21-22',round(nw_t(s['2021':'2022']),2))
