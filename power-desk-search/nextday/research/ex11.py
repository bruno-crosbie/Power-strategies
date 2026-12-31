import pandas as pd,numpy as np,sys
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common')
from desk import nw_t
z=pd.read_parquet('px/feat.parquet').sort_values(['h','td']); C={'mass':.25,'sp15':.25,'pjmw':1.25,'np15':.4}
for h in ['mass','sp15','pjmw','np15']:
    q=z[(z.h==h)&(z.da1>3)].drop_duplicates('td').set_index('td'); r=q.pda/q.da1
    X=pd.DataFrame({'c':1.,'l1':r.shift(1),'l5':r.shift(1).rolling(5).mean(),'rng':((q.hi-q.lo)/q.avg.clip(lower=5)).shift(1),'lev':np.log(q.da1/q.m5.clip(lower=3)),'lp':np.log(q.da1),'mon':(q.index.dayofweek==0)*1.,'fri':(q.index.dayofweek==4)*1.,
      's':np.sin(2*np.pi*q.index.dayofyear/365),'k':np.cos(2*np.pi*q.index.dayofyear/365),'lvol':np.log(q.vol).shift(1),'jl':np.log(q.avg.clip(lower=3)).diff().shift(1)}).replace([np.inf,-np.inf],np.nan)
    ok=X.notna().all(axis=1)&r.notna(); X=X[ok].clip(-10,12); y=r[ok].clip(-.4,.4); q=q[ok]
    m=X.iloc[:,1:].mean(); s=X.iloc[:,1:].std()  # scale only
    P=pd.Series(np.nan,index=X.index); per=X.index.to_period('Q')
    for p in per.unique():
        tr=X.index<(p.start_time-pd.Timedelta(days=5)); te=per==p
        if tr.sum()<250: continue
        A=X[tr]; mu=A.iloc[:,1:].mean(); sd=A.iloc[:,1:].std().replace(0,1); Z=((A.iloc[:,1:]-mu)/sd).assign(c=1.); W=((X[te].iloc[:,1:]-mu)/sd).assign(c=1.)
        b=np.linalg.solve(Z.T@Z+np.diag([200.]*(Z.shape[1]-1)+[0]),Z.T@y[tr]); P[te]=W.values@b
    P=P.dropna(); g=q.loc[P.index]; e=P*g.da1
    for k in [0,.5]:
        pos=np.where(e>C[h]+k,1,np.where(e<-C[h]-k,-1,0)); pl=pd.Series(pos*g.pda-abs(pos)*C[h],index=P.index)
        print(h,'edge>',k,'n',(pos!=0).sum(),'short/long',(pos>0).sum(),(pos<0).sum(),'net/MWh',round(pl.sum()/max(1,(pos!=0).sum()),2),'t',round(nw_t(pl),2),{yr:round(nw_t(x),1) for yr,x in pl.groupby(pl.index.year)})
