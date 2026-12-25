"""ICE next-day peak contracts against their settlement price, seen period only."""
import pandas as pd,numpy as np,glob,statsmodels.api as sm
o=[]
for f in sorted(glob.glob('/tmp/us/ice/*.xlsx')):
    d=pd.read_excel(f);d.columns=['hub','trade','s','e','hi','lo','avg','chg','vol','n','cp'];o.append(d)
I=pd.concat(o);I['hub']=I.hub.str.strip()
for c in('trade','s','e'):I[c]=pd.to_datetime(I[c],errors='coerce')
P=pd.read_pickle('/tmp/us/prices.pkl')
K={'PJM WH Real Time Peak':('PJM','rt','Western Hub LMP',7,23),'SP15 EZ Gen DA LMP Peak':('CAISO','da','SP-15 LMP',6,22),'NP15 EZ Gen DA LMP Peak':('CAISO','da','NP-15 LMP',6,22),'Nepool MH DA LMP Peak':('ISONE','da','Internal Hub LMP',7,23),'Indiana Hub RT Peak':('MISO','rt','Indiana Hub LMP',6,22)}
O=[]
for k,(m,t,u,a,b) in K.items():
    for kk in('da','rt'):
        x=P[m][kk,u];h=x.index.get_level_values(1);y=x[(h>=a)&(h<b)].groupby(level=0).agg(['mean','size']);y=y['mean'][y['size']>=15]
        if kk==t:settle=y
        else:other=y
    i=I[(I.hub==k)&(I.s==I.e)&(I.trade>='2020-10-20')&(I.s<='2025-06-23')].copy();i['set']=i.s.map(settle);i['oth']=i.s.map(other);i=i.dropna(subset=['set']);i['pn']=i.avg-i.set;i['hub']=k;O.append(i)
    w=sm.OLS(i.pn.values,np.ones(len(i))).fit(cov_type='HAC',cov_kwds={'maxlags':5});print(k,len(i),'avg',round(i.avg.mean(),1),'sell pnl',round(i.pn.mean(),2),'t',round(w.tvalues[0],2),'median',round(i.pn.median(),2),'spread hi-lo',round((i.hi-i.lo).median(),2),i.groupby(i.s.dt.year).pn.mean().round(2).to_dict(),'corr',round(i.avg.corr(i.set),2))
pd.concat(O).to_parquet('/tmp/us/ice_seen.parquet');print(I.hub.value_counts())
