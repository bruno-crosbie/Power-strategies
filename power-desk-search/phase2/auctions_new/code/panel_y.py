"""SPP annual auction panel (bids mid-May of year y). Candidates: paths non-load holders bought in last year's annual auction or in the monthly auctions for January to May of y.
Day-ahead prices to 10 May. One row per product; outcome per delivery month kept in pay_<k>."""
import sys; sys.path.insert(0,'/home/user/power-strategies/power-desk-search/phase2/auctions_new')
import transfer as T, numpy as np, pandas as pd, warnings; warnings.simplefilter('ignore')
y0,y1=map(int,sys.argv[1:3]); mk=T.Market('spp').load(day_cut=f'{y1+1}-05-31' if y1<2024 else '2024-12-31'); D=T.ne_data(mk); L=T.loads(mk); A=mk.A[mk.A.bs=='BUY']
phi=mk.fund.groupby(mk.fund.index.to_period('M')).mean()
def lk(t,key,a,b):
    if key not in t.index: return np.full(len(a),np.nan)
    r=t.loc[key]; v=np.append(r.values,np.nan); return v[r.index.get_indexer(b)]-v[r.index.get_indexer(a)]
def net(m,c,s,t):
    z=lk(D.month,(m,c),s,t); return np.where(z>0,z*phi.get(m,.9),z)
R=[]
for y in range(y0,y1+1):
    Y=pd.Period(f'{y}-06','M'); ld=L[max(y-1,2014)]; b=A[~A.mp.astype(str).isin(ld)]
    b=b[(b.am==Y-12)|((b.am>=Y-5)&(b.am<Y))].assign(yr=lambda x:x.am==Y-12)
    g0=b.assign(src=b.src.astype(str),snk=b.snk.astype(str),cls=b.cls.astype(str),mp=b.mp.astype(str)).groupby(['cls','src','snk']).agg(mw=('mw','sum'),nh=('mp','nunique')).reset_index()
    ya=b[b.yr].assign(src=b.src.astype(str),snk=b.snk.astype(str),cls=b.cls.astype(str),mp=b.mp.astype(str)).groupby(['cls','src','snk']).mp.nunique().rename('nhy'); g0=g0.join(ya,on=['cls','src','snk']).fillna({'nhy':0})
    for k in [z for z in D.long.index if z[0]==Y]:
        a,pm,n,c=k; ms=[pm+j for j in range(n)]
        if ms[-1]>pd.Period('2024-12','M'): continue
        g=g0[g0.cls==c].copy(); s,t=g.src.values,g.snk.values; h=sum(mk.hrs[m][c] if m in mk.hrs else 0 for m in ms); g['auc']=str(Y); g['pm']=str(pm); g['n']=n; g['h']=h
        hp=lambda m: mk.hrs.get(m,{c:350})[c]
        g['px']=lk(D.long,k,s,t)/h; q=(Y-12,pm-12,n,c); hl=sum(hp(m-12) for m in ms); g['pxl']=lk(D.long,q,s,t)/hl
        g['ly']=sum(np.nan_to_num(net(m-12,c,s,t)) for m in ms)/hl; g['ly2']=sum(net(m-24,c,s,t) for m in ms)/hl
        W=np.array([net(Y-j,c,s,t)/hp(Y-j) for j in range(2,14)]); g['p12']=np.nanmean(W,0); g['s12']=np.nanstd(W,0); g['p3']=np.nanmean(W[:3],0); g['mlast']=lk(D.price,(Y-1,Y-1,c),s,t)/hp(Y-1); g['m12']=np.nanmean([lk(D.price,(Y-j,Y-j,c),s,t)/hp(Y-j) for j in range(1,13)],0)
        for j,m in enumerate(ms): g[f'pay{j}']=mk.pay(m,c,s,t)
        R.append(g)
o=pd.concat(R); f=o.select_dtypes('float').columns; o[f]=o[f].astype('float32'); o.to_parquet(f'spp/panel_y_{y1}.parquet'); print(o.shape); print(o.groupby('auc').size().to_dict(),o.isna().mean().round(2).to_dict())
