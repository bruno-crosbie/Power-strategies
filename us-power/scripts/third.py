"""Score rules-third-test.md once."""
import sys;sys.path.insert(0,'/tmp/us/scripts');sys.argv=['x','fund','full'];import search3;from search3 import *
from joblib import Parallel,delayed
P=pd.read_pickle('/tmp/us/prices.pkl');o=[]
for m in P:
    for k,u in[k for k in P[m] if k[0]=='da']:
        d=pd.DataFrame({'da':P[m]['da',u],'rt':P[m]['rt',u]}).dropna();d.index.names=['date','h'];d=d.reset_index();d['m']=m;d['hub']=u;o.append(d[d.date<='2025-06-23'])
N=pd.read_parquet('/tmp/us/new_prices.parquet');T=pd.concat(o+[N[(N.date>'2025-06-23')&(N.date<='2026-12-19')]]);D=feats(T).replace([np.inf,-np.inf],np.nan);D['w']=1/D.groupby('m').hub.transform('nunique');D,P0,DA=prep(D,'fund');D=D.reset_index(drop=True)
search3.model=lambda mc=None,seed=1:lgb.LGBMRegressor(n_estimators=200,learning_rate=.05,num_leaves=31,min_child_samples=2500,subsample=.5,subsample_freq=1,colsample_bytree=.5,reg_lambda=50,verbose=-1,n_jobs=1,random_state=seed,max_bin=127,monotone_constraints=mc)
F=[pd.Timestamp(x) for x in('2022-01-01','2022-07-01','2023-01-01','2023-07-01','2024-01-01','2024-07-01','2025-01-01','2025-06-24','2026-01-01','2026-07-01','2027-01-01')]
def job(i):
    te=(D.date>=F[i])&(D.date<F[i+1]);tr=(D.date<F[i]-pd.Timedelta(days=2))&(D.date>='2021-03-15');a=[fitpred(D,P0,DA,tr,te,.6,s) for s in(1,2)];return te[te].index,np.mean([x[0] for x in a],0),np.mean([x[1] for x in a],0)
D['e']=np.nan;D['sg']=np.nan
for i,s,e in Parallel(4,mmap_mode='r')(delayed(job)(i) for i in range(len(F)-1)):D.loc[i,'sg']=s;D.loc[i,'e']=e
b=pd.read_parquet('/tmp/us/Dfull.parquet');g=b.groupby(['m','date']).agg(qh=('hdd','mean'),qc=('cdd','mean'),qn=('nl_r','max')).reset_index().sort_values('date')
for c in('qh','qc','qn'):g[c]=g.groupby('m')[c].transform(lambda s:s.expanding(200).rank(pct=True))
D=D.merge(g,on=['m','date'],how='left');D['stress']=(D.qh>.9)|(D.qc>.9)|(D.qn>.9)
D[['m','hub','date','h','s','sc','w','e','sg','da','stress']].to_parquet('/tmp/us/third.parquet');print('saved',D.shape,D.date.max())
