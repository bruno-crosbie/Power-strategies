"""Limit-price bids on the frozen orders: supply offered at yesterday's day-ahead price less k, load bid at that price plus k. A leg that does not clear is lost, so the book is no longer balanced."""
import warnings; warnings.filterwarnings('ignore')
from impact2 import *
fx,da,_=E.data(d=P2+'final_fix'); W=pd.read_parquet(P2+'w_fix.parquet')['2007':'2024']; i=IDX.get_indexer(W.index); p=da[i]; p1=da[i-1]; R=[]
for k in(None,5,15,40):
    v=W.to_numpy(float); f=np.ones_like(v) if k is None else np.where(v>0,p>=p1-k,p<=p1+k); w=pd.DataFrame(v*f,index=W.index,columns=W.columns); b=E.pnl(w,fx); net=np.abs(w.to_numpy().reshape(-1,11,24).sum(1)).mean()
    for q,a,z in(('2007-21','2007','2021'),('2022-24','2022','2024')): r=E.stat(b,a,z); R.append(dict(margin='price-taking' if k is None else f'${k}',period=q,mw_filled=round((np.abs(v*f)[(w.index>=a)&(w.index<=z+'-12-31')]).sum()/np.abs(v[(w.index>=a)&(w.index<=z+'-12-31')]).sum(),3),mean_abs_net_mw=round(net,1),**r)); E.log(f'LIMIT {k}',q,r,'diagnostic, before own impact')
R=pd.DataFrame(R); print(R.to_string()); R.to_csv(OUT+'limit_price_bids.csv',index=False)
