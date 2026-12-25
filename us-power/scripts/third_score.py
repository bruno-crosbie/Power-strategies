import sys,json;sys.path.insert(0,'/tmp/us/scripts')
import pandas as pd,numpy as np,statsmodels.api as sm
D=pd.read_parquet('/tmp/us/third.parquet');T4=['CAISO','ERCOT','ISONE','MISO'];A,Z=pd.Timestamp('2025-06-24'),pd.Timestamp('2026-12-19')
C=D.m.map({'PJM':1.,'ISONE':1.}).fillna(.5)
def sc(p,cost,a,z,mk):
    k=(D.date>=a)&(D.date<=z)&D.m.isin(mk);d=D[k];p=p[k];c=cost[k] if hasattr(cost,'index') else cost;r=(p*d.s-c*p.abs())*d.w;v=p.abs()*d.w;q=r.groupby(d.date).sum().reindex(pd.date_range(a,z),fill_value=0.);V=v.sum()
    w=sm.OLS(q.values,np.ones(len(q))).fit(cov_type='HAC',cov_kwds={'maxlags':5});bm=(r.groupby(d.m).sum()/v.groupby(d.m).sum())
    return dict(net=q.sum()/V,t=float(w.tvalues[0]),sharpe=q.mean()/q.std()*365**.5,ex5=(q.sum()-q.nlargest(5).sum())/V,win=float((q[q!=0]>0).mean()),active=float((p>0).mean()),worst=float(q.min()/q.std()),**{m:float(x) for m,x in bm.items()},gross=float((p*d.s*d.w).sum()/V)),q,r.groupby([d.date,d.m]).sum()
def rule(th=.9,k=1.,fl=15,cost=C,stress=True):
    x=((D.e>k+cost)/D.sg.clip(lower=fl)).where(D.sg.notna(),0);return x.where(~D.stress,0) if stress else x
if __name__=='__main__':
    p=rule(k=.5);O={};S=lambda n,p,c,a,z,mk:O.__setitem__(n,sc(p,c,a,z,mk)[0])
    S('TEST',p,C,A,Z,T4);S0,E0=pd.Timestamp('2022-01-01'),pd.Timestamp('2025-06-23');S('seen (4 markets)',p,C,S0,E0,T4)
    S('test, $1 cost',p,1.,A,Z,T4);S('test, no stand-aside',rule(k=.5,stress=False),C,A,Z,T4);S('test, sell every hour',(1/D.sg.clip(lower=15)).fillna(0),C,A,Z,T4);S('test, NYISO',p,C,A,Z,['NYISO']);S('test, 5 markets',p,C,A,Z,T4+['NYISO'])
    S('test, MISO+CAISO only',p,C,A,Z,['MISO','CAISO'])
    pd.set_option('display.width',250);print(pd.DataFrame(O).T.round(2).to_string());json.dump(O,open('/tmp/us/third.json','w'))
    r,q,mk=sc(p,C,A,Z,T4);print(q.nsmallest(5),q.nlargest(5));print(q.groupby(q.index.to_period('Q')).sum().round(1).to_dict())
