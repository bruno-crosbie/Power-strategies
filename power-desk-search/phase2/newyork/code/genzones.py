from genmatch import *
names=pd.read_csv('/home/user/desk/phase2/newyork/ref/gen_names.csv'); zone=dict(zip(names['Generator PTID'].astype(str),names['Zone']))
H={}; X={}; info={}
for m in pd.date_range('2023-01-01','2026-08-01',freq='MS'):
    L=genlmp(m); ts=pd.date_range(m,m+pd.offsets.MonthEnd(0)+pd.Timedelta('23h'),freq='h'); L=L.reindex(ts); P=L.to_numpy('float32'); nodes=np.array(L.columns)
    g=pd.read_parquet(D+f'bids/gen_{m:%Y%m}.parquet'); g['ts']=g.ts.dt.tz_localize('UTC').dt.tz_convert('America/New_York').dt.tz_localize(None); g['i']=((g.ts-m)/pd.Timedelta('1h')).astype(int); g=g[(g.i>=0)&(g.i<len(ts))].drop_duplicates(['id','i'])
    for gid,q in g.groupby('id'):
        O=q[[f'p{k}' for k in range(1,13)]].to_numpy('float32'); O=O[:,~np.all(np.isnan(O),0)]
        if O.shape[1]==0: continue
        d=np.abs(P[q.i.to_numpy()][:,:,None]-O[:,None,:]); c=(d<.006).any(2).sum(0); e=(d<.106).any(2).sum(0)*.012/.212
        h=H.setdefault(gid,{}); x=X.setdefault(gid,{})
        for n,a,b in zip(nodes[(c>0)|(e>.05)],c[(c>0)|(e>.05)],e[(c>0)|(e>.05)]): h[n]=h.get(n,0)+a; x[n]=x.get(n,0)+b
        info[gid]=max(info.get(gid,0),float(np.nanmax(q.ul)) if q.ul.notna().any() else 0)
    print(m.date(),flush=True)
import pickle; pickle.dump((H,X,info),open('/home/user/desk/phase2/newyork/gz.pkl','wb'))
R=[]
for gid,h in H.items():
    s=pd.Series({n:(h[n]-X[gid][n])/np.sqrt(max(X[gid][n],1)) for n in h}).sort_values(ascending=False)
    if len(s)==0: continue
    z=[str(zone.get(n)) for n in s.index]; zs=pd.Series(s.to_numpy(float),index=z).groupby(level=0).max().sort_values(ascending=False)
    R.append(dict(id=gid,mw=info[gid],zone=zs.index[0] if len(zs) else None,score=zs.iloc[0] if len(zs) else 0,zone2=zs.index[1] if len(zs)>1 else None,score2=zs.iloc[1] if len(zs)>1 else 0,hits=h[s.index[0]]))
R=pd.DataFrame(R); R['ok']=(R.score>4)&(R.score>R.score2*1.15); R.to_parquet('/home/user/desk/phase2/newyork/genzone.parquet'); print(len(R),R.mw.sum()); q=R[(R.score>4)&(R.score>R.score2*1.15)]; print('assigned',len(q),q.mw.sum()); print(q.groupby('zone').mw.agg(['size','sum']))
