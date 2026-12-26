# own impact on the older years: same method, hourly day-ahead congestion from the saved monthly price files (to 2015) and the first-phase panel (2016-17)
import sys; sys.path.insert(0,'/home/user/desk/phase2/miso/src'); import imp as I; from imp import *
z=np.load(O+'w/once_older_2012_2017.npz'); W=z['W']; dd=pd.DatetimeIndex(z['dates'])[z['i']]; nd=z['nodes'].astype(str); s=np.load(O+'ddold/status.npz'); fi=s['fill'][pd.DatetimeIndex(s['dates']).get_indexer(dd)]; sj=pd.Index(s['nodes'].astype(str)).get_indexer(nd); rows=[]
px=None; pm=None; N0=I.N
for u in range(4,len(dd),12):
    t=dd[u]; m=f'{t:%Y%m}'
    if t.year<=2015:
        if m!=pm: q=np.load(O+f'px/{m}.npz',allow_pickle=True); px=(q['days'].astype(str),q['nodes'].astype(str),q['dc']); pm=m
        dy,nn,dc=px; X=dc[np.where(dy==f'{t:%Y%m%d}')[0][0]].astype('float32')
    else: nn=nodes; X=np.asarray(np.load(R+'dac.npy',mmap_mode='r')[at(t)])
    I.ni=pd.Index(nn); I.N=len(nn); I.dates=pd.DatetimeIndex([t]); I.dacH=X[None]; w=W[u]*np.where(sj[:,None]>=0,fi[u][sj],1); k=I.ni.get_indexer(nd); g=np.zeros((len(nn),4),'float32'); g[k[k>=0]]=w[k>=0]; rows+=I.day(g,0)
r=pd.DataFrame(rows); h=S.HRS[r.b.values]; r['x']=r.n5*h; r['m']=r.gmw*h; r['y']=r.d//10000; b=r.groupby('y')[['x','m']].sum(); k=b.x/b.m; print(k.round(3).to_dict(),'all',round(r.x.sum()/r.m.sum(),3),{c:round(float((r[c]*h).sum()/r.m.sum()),3) for c in('n2','n10')},'others>5MW',round(float((r.mw_other_gt5*r.m).sum()/r.m.sum()),2))
RES=F+'results/'; d=pd.read_csv(RES+'daily_older_2012_2017.csv',index_col=0,parse_dates=True); kk=k.reindex(d.index.year).values; o=[]
for sz in(.25,.5,1,2,3):
    for c in(.25,.35,.5): n=sz*(d.gross-(c+kk*sz)*d.mwh); o.append(dict(size=sz,gross_mw=round(sz*d.mwh.mean()/24),cost=c,net_per_year_k=round(n.sum()/len(n)*365/1e3),t=round(desk.nw_t(n),2)))
o=pd.DataFrame(o); o.to_csv(RES+'older_size_after_impact.csv',index=False); print(o.to_string()); n=d.gross-(.25+kk)*d.mwh; print((n.groupby(n.index.year).sum()/1e3).round().to_dict(),'losing months',int((n.resample('MS').sum()<0).sum())); w=d.net.nsmallest(3); print(w.to_dict())
