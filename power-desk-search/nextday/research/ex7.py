import pandas as pd,numpy as np,sys
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common')
from desk import nw_t
f=pd.read_parquet('px/fmm.parquet'); e=pd.read_parquet('px/eia_h.parquet')
e=e[e.h.isin(['sp15','np15'])]; e['utc']=e.utc-pd.Timedelta('1h')
da=e[e.m=='da'].pivot_table(index='utc',columns='h',values='p'); r5=e[e.m=='rt'].pivot_table(index='utc',columns='h',values='p')
j=f.set_index('utc')[['t','sp15','np15']].join(da,rsuffix='_da').join(r5,rsuffix='_r5').dropna(subset=['sp15_da']); j['he']=j.t.dt.hour+1; j['d']=j.t.dt.normalize(); j['y']=j.t.dt.year
for h in ['sp15','np15']: j[h+'_s']=j[h+'_da']-j[h]; j[h+'_s5']=j[h+'_da']-j[h+'_r5']
j.to_parquet('px/caiso_h.parquet')
print(j.groupby('y')[['sp15_s','sp15_s5','np15_s','np15_s5']].agg(['mean','median']).round(2).to_string())
print(j.pivot_table(index='he',columns='y',values='sp15_s').round(1).to_string())
for h in ['sp15','np15']:
  for nme,k in [('all',range(1,25)),('peak7-22',range(7,23)),('eve17-22',range(17,23)),('solar9-16',range(9,17)),('night',[1,2,3,4,5,6,23,24])]:
    q=j[j.he.isin(k)].groupby('d')[h+'_s'].sum(); w=q.groupby(q.index.year)
    print(h,nme,'t',round(nw_t(q),2),{y:(round(s.mean()/len(k),2),round(nw_t(s),1)) for y,s in w})
