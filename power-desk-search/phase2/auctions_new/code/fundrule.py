"""Which funding cut adds up to SPP's published uplift? Collected amount under a path-by-path cut and a holder-net cut, 2019-2024; daily path-level rate that would add up."""
import sys; sys.path.insert(0,'/home/user/power-strategies/power-desk-search/phase2/auctions_new')
import transfer as T, numpy as np, pandas as pd, glob
mk=T.Market('spp').load(); F=pd.read_parquet('spp/fund.parquet'); out=[]
for y in range(2016,2025):
    L=[]
    for yy in (y-1,y):
        for f in glob.glob(f'spp/arr/{yy}_*LTCR_RES*'):
            x=pd.read_csv(f); x['mp']=x['Market Participant Short Name'].astype(str) if 'Market Participant Short Name' in x else 'LTCR'; L.append(x)
    L=pd.concat(L); L['StartDate']=pd.to_datetime(L.StartDate); L['EndDate']=pd.to_datetime(L.EndDate)
    for m in pd.period_range(f'{y}-01',f'{y}-12',freq='M'):
        t0=m.start_time; a=mk.A[(mk.A.StartDate<=t0)&(mk.A.EndDate>t0)]; l=L[(L.StartDate<=t0)&(L.EndDate>t0)]; H=None; pp=0
        for c in ('ON','OFF'):
            w=mk.daily[c]; w=w[(w.index>=t0)&(w.index<=m.end_time)]; col=pd.Index(w.columns.astype(str)); W=np.nan_to_num(w.values); q=a[a.cls==c]; lc=l[l.Class==c]
            s=np.r_[q.src.astype(str).values,lc.Source.values]; k=np.r_[q.snk.astype(str).values,lc.Sink.values]; mw=np.r_[np.where(q.bs.astype(str)=='BUY',1,-1)*q.mw.values,lc.MW.values]; o=np.r_[q.mp.astype(str).values,lc.mp.astype(str).values]
            i,j=col.get_indexer(s),col.get_indexer(k); g=(i>=0)&(j>=0); z=pd.DataFrame(dict(i=i[g],j=j[g],mw=mw[g],o=o[g])).groupby(['o','i','j'],as_index=False).mw.sum()     # netted per holder and path
            code,un=pd.factorize(z.o); X=np.zeros((len(un),W.shape[1]),'f4'); np.add.at(X,(code,z.j),z.mw); np.add.at(X,(code,z.i),-z.mw); h=pd.DataFrame(X@W.T,index=un); H=h if H is None else H.add(h,fill_value=0)
            for b in range(0,len(z),20000): v=z.iloc[b:b+20000]; pp=pp+np.maximum((W[:,v.j]-W[:,v.i])*v.mw.values.astype('f4'),0).sum(1)
        d=w.index; f=F.reindex(d); r=1-f['TCR Funding Percentage'].clip(0,1)
        out.append(pd.DataFrame(dict(d=d,uplift=f['TCR Uplift'].values,rate=r.values,net=H.sum(0).values,holderpos=np.maximum(H,0).sum(0).values,pathpos=pp)))
o=pd.concat(out).dropna(); o.to_parquet('spp/fundrule.parquet'); o['y']=o.d.dt.year; k=o[o.d<'2024-12-01']
g=k.assign(by_path=k.rate*k.pathpos,by_holder=k.rate*k.holderpos).groupby('y')[['uplift','by_holder','by_path']].sum()/1e6; g['holder_ratio']=g.by_holder/g.uplift; g['path_ratio']=g.by_path/g.uplift; print(g.round(2).to_string()); g.round(3).to_csv('/home/user/power-strategies/power-desk-search/phase2/auctions_new/results/funding_rule_check.csv')
