import pandas as pd,numpy as np,json
SP={}
P=pd.read_pickle('prices.pkl');D=pd.read_parquet('D.parquet');E=pd.read_parquet('eia930.parquet')
import statsmodels.api as sm
for a,z,n in(('2022-07-01','2023-12-31','val'),('2024-01-01','2025-06-23','test')):
    d=D[(D.date>=a)&(D.date<=z)].dropna(subset=['dart','err','f_err']).copy();d['un']=d.err-d.f_err;d['sp']=-d.dart
    o=[]
    for m,g in d.groupby('m'):
        s=g.sp.clip(*g.sp.quantile([.01,.99]));X=np.column_stack([g.f_err/g.err.std(),g.un/g.err.std()]);r=sm.OLS(s,sm.add_constant(X)).fit(cov_type='HAC',cov_kwds={'maxlags':20});o.append((m,*r.params[1:].round(2),*r.tvalues[1:].round(1)))
    SP[n]=[dict(m=r[0],pred=float(r[1]),unpred=float(r[2]),t_pred=float(r[3]),t_unpred=float(r[4])) for r in o]
    print(n);print(pd.DataFrame(o,columns=['m','pred','unpred','t_pred','t_unpred']).to_string())
HUB={'ERCOT':'North LMP','PJM':'Western Hub LMP','NYISO':'J - New York City LMP','ISONE':'Internal Hub LMP','MISO':'Indiana Hub LMP','SPP':'South Hub LMP','CAISO':'SP-15 LMP'}
C=pd.read_parquet('C_trades.parquet');e=C.groupby(['date','m']).p.sum().unstack().round(0);print(e.loc['2022-12-20':'2022-12-28']);print(e.loc['2021-01-01':'2021-03-01'])
q=C.groupby('date').p.sum();print('tot',q.sum(),'ex Elliott',q[~q.index.isin(pd.to_datetime(['2022-12-23','2022-12-24']))].sum(), 'share win',(q>0).mean())
# always sell by market, full sample, for the market page
f=D.dropna(subset=['dart']);print(f[(f.date>='2021-03-01')].groupby(['m',f.date.dt.year]).dart.mean().unstack().round(2))

json.dump(SP,open('split.json','w'))
