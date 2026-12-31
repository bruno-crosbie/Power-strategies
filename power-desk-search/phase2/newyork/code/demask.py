"""Zone of each masked virtual or price-capped load id, from public files: cleared MW by zone and hour (P-59) must equal the sum of bids in the money at that zone's price."""
from common2 import *
from scipy.optimize import nnls
def month(m,verbose=False):
    x=pd.read_parquet(D+f'bids/load_{m:%Y%m}.parquet'); x=x[x.fc.isna()&x.fx.isna()]; x['ts']=x.ts.dt.tz_localize('UTC').dt.tz_convert('America/New_York').dt.tz_localize(None)   # bid files are stamped in UTC
    ts=pd.date_range(m,m+pd.offsets.MonthEnd(0)+pd.Timedelta('23h'),freq='h'); T=len(ts); x['i']=((x.ts-m)/pd.Timedelta('1h')).astype(int); x=x[(x.i>=0)&(x.i<T)]
    a=pd.read_parquet(D+f'da/{m:%Y%m}.parquet'); a=a[a.zone.isin(Z)]; pz=a.pivot_table(index='ts',columns='zone',values='p',aggfunc='mean').reindex(index=ts,columns=Z).to_numpy(float)
    z=pd.read_parquet(D+f'zbl/{m:%Y%m}.parquet'); f=lambda c:z.pivot_table(index='ts',columns='Name',values=c,aggfunc='mean').reindex(index=ts,columns=Z).to_numpy(float)
    Y={'VS':-f('Virtual Supply'),'VL':f('Virtual Load'),'PC':f('Price Cap Load')}
    b=pd.concat([x[['id','i','bidder',f'm{k}',f'p{k}']].set_axis(['id','i','bidder','m','p'],axis=1) for k in(1,2,3)]).dropna(); b=b[b.m!=0]
    res=[]; fits=[]
    for side in(-1,1):
        q=b[np.sign(b.m)==side]; ids=np.array(sorted(q.id.unique())); ix=np.searchsorted(ids,q.id.to_numpy()); K=len(ids)
        A=np.zeros((T,11,K),'float32'); mw=np.abs(q.m.to_numpy()); i=q.i.to_numpy(); p=q.p.to_numpy()
        for zz in range(11):
            on=(pz[i,zz]>=p-.005) if side<0 else (pz[i,zz]<=p+.005); np.add.at(A[:,zz],(i[on],ix[on]),mw[on])
        cats=['VS'] if side<0 else ['VL','PC']
        score=np.zeros((len(cats),11,K))
        for c,cat in enumerate(cats):
            for zz in range(11):
                y=Y[cat][:,zz]; ok=np.isfinite(y)&np.isfinite(pz[:,zz])
                s,_=nnls(A[ok,zz].astype(float),y[ok],maxiter=20*K); score[c,zz]=s; r=y[ok]-A[ok,zz]@s; fits.append((cat,Z[zz],y[ok].mean(),1-(r**2).sum()/max(((y[ok]-y[ok].mean())**2).sum(),1e-9)))
        sc=score.reshape(-1,K); best=sc.argmax(0); tot=sc.sum(0)
        res.append(pd.DataFrame(dict(id=ids,side=side,cat=[cats[k//11] for k in best],zone=[Z[k%11] for k in best],weight=sc.max(0),total=tot,mean_mw=np.array([A[:,k%11,j].mean() for j,k in enumerate(best)]))))
    return pd.concat(res),pd.DataFrame(fits,columns=['cat','zone','mean_mw','r2']),(b,pz,Y)
if __name__=='__main__':
    r,f,_=month(pd.Timestamp('2025-01-01')); print(f.round(3).to_string()); print(r[r.mean_mw>1].sort_values('mean_mw',ascending=False).head(40).round(3).to_string()); q=r[r.total>0]; print('MW-weighted share with best weight>0.8:',(q.mean_mw*(q.weight>.8)).sum()/r.mean_mw.sum()); r.to_parquet('/tmp/r.parquet')
