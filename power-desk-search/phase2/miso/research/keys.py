# constraint keys: id where given, else id of the same branch+contingency, else the text itself. Output: hourly shadow price matrices, day-ahead and real-time
import pandas as pd,numpy as np,glob,sys
O='/home/user/desk/phase2/miso/'
def load(k,y0,y1):
    f=[x for x in sorted(glob.glob(O+f'cons/{k}_*.parquet')) if y0<=int(x[-14:-10])<=y1]; d=pd.concat([pd.read_parquet(x) for x in f]); return d
def build(y0,y1,out):
    a,r=load('da',y0,y1),load('rt',y0,y1); txt=lambda d:np.where(d.branch.isin(['nan','None','']),d.name+'|'+d['cont'],d.branch+'|'+d['cont'])
    a['tx'],r['tx']=txt(a),txt(r); al=pd.concat([a[['cid','tx']],r[['cid','tx']]]).drop_duplicates(); g=al[al.cid>0]
    mp=g.groupby('tx').cid.max()                                      # text -> id
    for d in(a,r): 
        m=d.cid<=0; q=d.tx.map(mp); d['key']=np.where(~m,d.cid.astype(str),np.where(q.notna(),q.fillna(0).astype('int64').astype(str),d.tx))
    ks=pd.Index(sorted(set(a.key)|set(r.key))); days=pd.date_range(f'{y0}-01-01',f'{y1}-12-31'); nm=pd.concat([a[['key','name','branch','cont']],r[['key','name','branch','cont']]]).drop_duplicates('key').set_index('key').reindex(ks)
    R={}
    for n,d in(('da',a),('rt',r)):
        t=days.get_indexer(d.date)*24+d.h.values; ok=days.get_indexer(d.date)>=0; e=pd.DataFrame(dict(t=t[ok].astype('int32'),k=ks.get_indexer(d.key[ok]).astype('int32'),mu=d.mu.values[ok].astype('float32'))).groupby(['t','k'],as_index=False).mu.sum(); e['mu']=e.mu.astype('float32'); e.to_parquet(O+f'mu_{n}_{out}.parquet',index=False)
        print(n,len(e),'days',d.date.nunique(),'no id',round((d.cid<=0).mean(),3),'keys',e.k.nunique())
    nm.reset_index().to_parquet(O+f'keys_{out}.parquet',index=False); print(len(ks))
if __name__=='__main__': build(int(sys.argv[1]),int(sys.argv[2]),sys.argv[3])
