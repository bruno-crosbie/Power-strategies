"""Stronger fit (all rows, 2 seeds, quarterly) for outright and hub-spread trades. arg1 outright|spread|spreadlag"""
import sys;sys.path.insert(0,'/tmp/us/scripts')
kind=sys.argv[1];sys.argv=['x','fund'];import search3;from search3 import *
from joblib import Parallel,delayed
if kind!='outright':
    P=pd.read_pickle('/tmp/us/prices.pkl');REF={'ERCOT':'North LMP','PJM':'Western Hub LMP','NYISO':'C - Central LMP','MISO':'Indiana Hub LMP','SPP':'South Hub LMP','CAISO':'SP-15 LMP'};o=[]
    for m,r in REF.items():
        for k,u in[k for k in P[m] if k[0]=='da' and k[1]!=r]:
            d=pd.DataFrame({'da':P[m]['da',u]-P[m]['da',r],'rt':P[m]['rt',u]-P[m]['rt',r]}).dropna();d.index.names=['date','h'];d=d.reset_index();d['m']=m;d['hub']=u;o.append(d)
    T=pd.concat(o);D=feats(T[T.date<='2025-06-23']).replace([np.inf,-np.inf],np.nan);D['w']=1/D.groupby('m').hub.transform('nunique')
D,P0,DA=prep(D,'fund')
if kind!='outright':D['hc']=D.hub.astype('category').cat.codes;P0=P0+['hc']
if kind=='spreadlag':DA=[]
D=D.reset_index(drop=True)
def mk(mc=None,seed=1):return lgb.LGBMRegressor(n_estimators=200,learning_rate=.05,num_leaves=31,min_child_samples=2500,subsample=.5,subsample_freq=1,colsample_bytree=.5,reg_lambda=50,verbose=-1,n_jobs=1,random_state=seed,max_bin=127,monotone_constraints=mc)
search3.model=mk
def job(t0):
    te=(D.date>=t0)&(D.date<t0+pd.DateOffset(months=6));tr=(D.date<t0-pd.Timedelta(days=2))&(D.date>='2021-03-15');a=[fitpred(D,P0,DA,tr,te,.6,s) for s in(1,2)];return te[te].index,np.mean([x[0] for x in a],0),np.mean([x[1] for x in a],0)
D['e']=np.nan;D['sg']=np.nan
for i,s,e in Parallel(4,mmap_mode='r')(delayed(job)(t) for t in pd.date_range('2022-01-01','2025-06-01',freq='6MS')):D.loc[i,'sg']=s;D.loc[i,'e']=e
D[['m','hub','date','h','s','sc','w','e','sg','da']].to_parquet(f'/tmp/us/s4_{kind}.parquet')
b=pd.read_parquet('/tmp/us/D.parquet')[['m','date','b','hdd','cdd','nl_r']];g=b.groupby(['m','date']).agg(hdd=('hdd','mean'),cdd=('cdd','mean'),nl=('nl_r','max')).reset_index().sort_values('date');ql=[]
for c in('hdd','cdd','nl'):g['q_'+c]=g.groupby('m')[c].transform(lambda s:s.expanding(200).rank(pct=True))
D=D.drop(columns=['hdd','cdd']).merge(g,on=['m','date'],how='left');st=(D.q_hdd>.98)|(D.q_cdd>.98)|(D.q_nl>.98);O={}
for k in(.5,1,2,3):
    for n in('step vol','curve capped','curve'):
        p=pos(D,k,n)
        for c in(.5,1.):O[f'{n} >{k} c{c}']=rep(p,c,d=D);O[f'{n} >{k} c{c} nostress']=rep(p.where(~st,0),c,d=D)
pd.set_option('display.width',250);print(kind);print(pd.DataFrame(O).T.round(2).to_string())
