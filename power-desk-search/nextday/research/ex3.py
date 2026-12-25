import pandas as pd,numpy as np
z=pd.read_parquet('ice.parquet')
z=z[(z.d0>='2020-01-01')&z.days.between(1,2)].drop_duplicates(['h','d0','d1'])
n=pd.read_parquet('px/peak.parquet')
p=z.pivot(index=['d0','d1'],columns='h',values='avg').reset_index()
for h in ['sp15','np15']:
    s=n[n.h==h].set_index('d')
    for c in ['da','rt']: p[f'{h}_{c}']=[s[c].reindex(pd.date_range(a,b)).mean(skipna=False) for a,b in zip(p.d0,p.d1)]
p['y']=p.d0.dt.year; p['q']=p.d0.dt.quarter
p['pv_sp']=p.pv-p.sp15_da; p['mc_np']=p.midc-p.np15_da; p['pv_spice']=p.pv-p.sp15; p['mc_npice']=p.midc-p.np15
print(p.groupby(['y','q'])[['pv_sp','mc_np','pv_spice','mc_npice']].agg(['count','mean','median','std']).round(1).to_string())
