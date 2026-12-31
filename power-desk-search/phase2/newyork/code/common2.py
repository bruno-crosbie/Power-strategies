import sys,glob,os; sys.path.insert(0,'/home/user/power-strategies/power-desk-search/phase2/newyork')
import numpy as np,pandas as pd, engine as E
D='/home/user/desk/phase2/newyork/data/'; OUT='/home/user/power-strategies/power-desk-search/phase2/newyork/results/'
Z=E.Z; IDX=pd.date_range('2002-01-01','2026-12-23')
def comp():
    p='/home/user/desk/phase2/newyork/comp.npz'
    if not os.path.exists(p):  # July 2026: 19 days rebuilt from 5-minute prices
        out={}
        for k in('da','rt'):
            x=pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(D+k+'/20*.parquet'))]+([pd.read_parquet('/home/user/desk/phase2/newyork/july26.parquet')] if k=='rt' else [])); x=x[x.zone.isin(Z)]; x['d']=x.ts.dt.normalize(); x['h']=x.ts.dt.hour
            cols=pd.MultiIndex.from_product([Z,range(24)])
            for c in('p','loss','cong'): out[k+c]=x.pivot_table(index='d',columns=['zone','h'],values=c,aggfunc='mean').reindex(index=IDX,columns=cols).to_numpy('float32')
        np.savez(p,**out)
    return dict(np.load(p))
def wbase(): return pd.read_parquet('/home/user/desk/phase2/newyork/w_fix.parquet').reindex(IDX,fill_value=0).to_numpy(float)
def fees(v): return np.clip(v,0,None)*.30+np.clip(-v,0,None)*.17
