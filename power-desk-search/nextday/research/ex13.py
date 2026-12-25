import pandas as pd,numpy as np,sys
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common')
from desk import nw_t
z=pd.read_parquet('px/feat.parquet').sort_values(['h','td']); C={'mass':.25,'sp15':.25,'pjmw':1.25,'np15':.4}; F=[]
for h in C:
    q=z[(z.h==h)&(z.da1>3)].drop_duplicates('td').copy(); r=(q.pda/q.da1); d=q.td.dt
    q['y_']=r.clip(-.4,.4); q['l1']=r.shift(1); q['l5']=r.shift(1).rolling(5).mean(); q['rng']=((q.hi-q.lo)/q.avg.clip(lower=5)).shift(1); q['lev']=np.log(q.da1/q.m5.clip(lower=3)); q['lp']=np.log(q.da1)-np.log(q.da1).shift(1).rolling(250,min_periods=20).mean()
    q['mond']=(d.dayofweek==0)*1.; q['fri']=(d.dayofweek==4)*1.; q['s']=np.sin(2*np.pi*d.dayofyear/365); q['k']=np.cos(2*np.pi*d.dayofyear/365); q['sum']=(d.month.isin([6,7,8,9]))*1.; q['jl']=np.log(q.avg.clip(lower=3)).diff().shift(1); F.append(q)
q=pd.concat(F).replace([np.inf,-np.inf],np.nan); K=['l1','l5','rng','lev','lp','mond','fri','s','k','sum','jl']; q=q.dropna(subset=K+['y_']); q[K]=q[K].clip(-3,3)
q['P']=np.nan; per=q.td.dt.to_period('Q')
for p in per[q.td>='2010'].unique():
    tr=q[q.td<p.start_time-pd.Timedelta(days=5)]; te=per==p; mu,sd=tr[K].mean(),tr[K].std(); Z=((tr[K]-mu)/sd).assign(c=1.); b=np.linalg.solve(Z.T@Z+np.diag([200.]*len(K)+[0]),Z.T@tr.y_); q.loc[te,'P']=((q.loc[te,K]-mu)/sd).assign(c=1.).values@b
q=q.dropna(subset=['P']); q['e']=q.P*q.da1; cal=pd.date_range('2020-10-01','2024-12-31')
for k in [0,.5]:
    tot=0
    for h in list(C)+['ALL']:
        g=q if h=='ALL' else q[q.h==h]; c=g.h.map(C); pos=np.where(g.e>c+k,1,np.where(g.e<-c-k,-1,0))
        for fill in ['avg','worst']:
            P=g.avg if fill=='avg' else np.where(pos>0,g.lo,g.hi); pl=pd.Series(np.asarray(pos*(np.asarray(P)-g.da.values)-abs(pos)*c.values),index=g.td.values).groupby(level=0).sum().reindex(cal,fill_value=0); n=int((abs(pos)*(g.td>='2020-10-01')).sum())
            print(k,h,fill,'n',n,'net/MWh',round(pl.sum()/max(n,1),2),'t',round(nw_t(pl),2),{y:round(nw_t(x),1) for y,x in pl.groupby(pl.index.year)},'23-24',round(nw_t(pl['2023':]),2))
# PJM single-hub rule: drop best 5 days, lagged-range rule
g=q[q.h=='pjmw'].set_index('td')
for a in [.05,.08]:
    pos=(g.rng>a)*1.; pl=(pos*(g.pda-1.25)).reindex(cal,fill_value=0); print('pjm lag range >',a,int(pos.sum()),round(pl.sum()/pos.sum(),2),round(nw_t(pl),2),'23-24',round(nw_t(pl['2023':]),2),'ex5',round(pl.sum()-pl.nlargest(5).sum(),0))
