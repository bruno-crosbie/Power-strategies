import sys;sys.path.insert(0,'/tmp/us/scripts')
from table import *
P=pd.read_pickle('/tmp/us/prices.pkl');o=[]
for m in P:
    for k,u in[k for k in P[m] if k[0]=='da']:
        d=pd.DataFrame({'da':P[m]['da',u],'rt':P[m]['rt',u]}).dropna();d.index.names=['date','h'];d=d.reset_index();d['m']=m;d['hub']=u;o.append(d)
T=pd.concat(o);T=T[T.date<='2025-06-23'];D=feats(T);D.to_parquet('/tmp/us/seen.parquet');print(D.shape);print(D.groupby('m').s.agg(['mean','std','size']).round(2))
