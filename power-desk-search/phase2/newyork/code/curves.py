"""Bid blocks within $60/MWh of the day-ahead price, by hour and by place where the shift factor is known (generator node, load zone, or border)."""
import sys; sys.path[:0]=['/home/user/desk/phase2/newyork/src']
from genmatch import *; import pickle
P2='/home/user/desk/phase2/newyork/'; O2=P2+'curves/'; os.makedirs(O2,exist_ok=True); WIN=60.
H,X,_=pickle.load(open(P2+'gz.pkl','rb')); gz=pd.read_parquet(P2+'genzone.parquet').set_index('id'); score=lambda g,n:(H[g][n]-X[g][n])/np.sqrt(max(X[g][n],1))
node={g:max(H[g],key=lambda n:score(g,n)) for g in H if H[g]}; good={g for g in gz.index if gz.ok[g]}
vz=pd.read_parquet(P2+'vzone.parquet'); loc=lambda s:s.dt.tz_localize('UTC').dt.tz_convert('America/New_York').dt.tz_localize(None)
px={'PJM':'PJM','ISNE':'NPX','ONT':'O H','HQT':'H Q','NLSO':'H Q'}
def month(m):
    p=O2+f'{m:%Y%m}.parquet'
    if os.path.exists(p): return
    ts=pd.date_range(m,m+pd.offsets.MonthEnd(0)+pd.Timedelta('23h'),freq='h'); T=len(ts); ix=lambda s:((s-m)/pd.Timedelta('1h')).round().astype(int)
    a=pd.read_parquet(D+f'da/{m:%Y%m}.parquet').pivot_table(index='ts',columns='zone',values='p',aggfunc='mean').reindex(ts); L=genlmp(m).reindex(ts); L=L.loc[:,~L.columns.duplicated()]; out=[]
    x=pd.read_parquet(D+f'bids/load_{m:%Y%m}.parquet'); x=x[x.fc.isna()&x.fx.isna()]; x['i']=ix(loc(x.ts)); x=x[(x.i>=0)&(x.i<T)].drop_duplicates(['id','i'])
    b=pd.concat([x[['id','i',f'm{k}',f'p{k}']].set_axis(['id','i','m','p'],axis=1) for k in(1,2,3)]).dropna(); b=b[b.m!=0]; b['side']=np.sign(b.m).astype(int); b=b.merge(vz[['id','side','cat','zone']],on=['id','side'],how='left').dropna(subset=['zone'])
    b['d']=b.p.to_numpy()-a[Z].to_numpy(float)[b.i.to_numpy(),[Z.index(z) for z in b.zone]]; b['k']=np.where(b.cat=='PC','cap','virt'); out.append(b.assign(place='Z:'+b.zone,mw=b.m.abs())[['i','place','k','mw','d']])
    g=pd.read_parquet(D+f'bids/gen_{m:%Y%m}.parquet'); g['i']=ix(loc(g.ts)); g=g[(g.i>=0)&(g.i<T)&g.id.isin(list(node))].drop_duplicates(['id','i']); nd=g.id.map(node); c=L.columns.get_indexer(nd); g=g[c>=0]; nd=nd[c>=0]; c=c[c>=0]
    M=g[[f'm{k}' for k in range(1,13)]].to_numpy('float32'); Q=g[[f'p{k}' for k in range(1,13)]].to_numpy('float32'); pv=np.nan_to_num(np.fmax.accumulate(np.where(np.isnan(M),-1,M),axis=1)); inc=np.diff(np.c_[np.zeros(len(M)),pv],axis=1).clip(0); ref=L.to_numpy(float)[g.i.to_numpy(),c]
    G=pd.DataFrame(dict(i=np.repeat(g.i.to_numpy(),12),place=np.repeat(('G:'+nd).to_numpy(),12),k=np.repeat(np.where(g.id.isin(good),'gen','gen_guess'),12),mw=inc.ravel(),d=(Q-ref[:,None]).ravel())); out.append(G)
    t=pd.read_parquet(D+f'bids/tran_{m:%Y%m}.parquet'); t['i']=ix(loc(t.ts)); t=t[(t.i>=0)&(t.i<T)&((t.to=='NYIS')|(t.fr=='NYIS'))]; t['ext']=np.where(t.to=='NYIS',t.fr,t.to); t=t[t.ext.isin(list(px))]
    TM=t[[f'm{k}' for k in range(1,12)]].to_numpy('float32'); TQ=t[[f'p{k}' for k in range(1,12)]].to_numpy('float32'); pv=np.nan_to_num(np.fmax.accumulate(np.where(np.isnan(TM),-1,TM),axis=1)); ti=np.diff(np.c_[np.zeros(len(TM)),pv],axis=1).clip(0)
    pe=np.full(len(t),np.nan)
    for e in px: q=(t.ext==e).to_numpy(); pe[q]=a[px[e]].to_numpy(float)[t.i.to_numpy()[q]]
    out.append(pd.DataFrame(dict(i=np.repeat(t.i.to_numpy(),11),place=np.repeat(('B:'+t.ext).to_numpy(),11),k='imp',mw=ti.ravel(),d=(TQ-pe[:,None]).ravel())))
    y=pd.concat(out).dropna(); y=y[(y.mw>0)&(y.d.abs()<=WIN)]; y['d']=y.d.round(1); y=y.groupby(['i','place','k','d'],as_index=False).mw.sum(); y['mw']=y.mw.astype('float32'); y['d']=y.d.astype('float32'); y['i']+=int(np.searchsorted(np.arange(0),0)); y['m']=m; y.drop(columns='m').to_parquet(p)
if __name__=='__main__':
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(2) as ex: list(ex.map(month,pd.date_range('2022-01-01','2026-08-01',freq='MS')))
    print('done')
