"""Rebuild SPP's daily TCR payment from awards + long-term allocations and compare with the base implied by the published uplift and funding percentage."""
import sys; sys.path.insert(0,'/home/user/power-strategies/power-desk-search/phase2/auctions_new')
import transfer as T, numpy as np, pandas as pd, glob
mk=T.Market('spp').load(); F=pd.read_parquet('spp/fund.parquet'); out=[]
for y in range(2019,2025):
    L=[]
    for yy in (y-1,y):
        for f in glob.glob(f'spp/arr/{yy}_*LTCR_RES*'):
            x=pd.read_csv(f); x['mp']=x['Market Participant Short Name'].astype(str) if 'Market Participant Short Name' in x else 'LTCR'; L.append(x)
    L=pd.concat(L); L['StartDate']=pd.to_datetime(L.StartDate); L['EndDate']=pd.to_datetime(L.EndDate)
    for m in pd.period_range(f'{y}-01',f'{y}-12',freq='M'):
        t0=m.start_time; a=mk.A[(mk.A.StartDate<=t0)&(mk.A.EndDate>t0)]; l=L[(L.StartDate<=t0)&(L.EndDate>t0)]
        tot=netpos=abs_=pospath=0
        for c in ('ON','OFF'):
            w=mk.daily[c]; w=w[(w.index>=t0)&(w.index<=m.end_time)]; col=pd.Index(w.columns.astype(str)); W=np.nan_to_num(w.values)
            q=a[a.cls==c]; sg=np.where(q.bs.astype(str)=='BUY',1,-1)*q.mw.values; s=np.r_[q.src.astype(str).values,l[l.Class==c].Source.values]; k=np.r_[q.snk.astype(str).values,l[l.Class==c].Sink.values]; mw=np.r_[sg,l[l.Class==c].MW.values]; o=np.r_[q.mp.astype(str).values,l[l.Class==c].mp.values]
            i,j=col.get_indexer(s),col.get_indexer(k); g=(i>=0)&(j>=0); i,j,mw,o=i[g],j[g],mw[g],pd.factorize(o[g])[0]
            X=np.zeros((o.max()+1,W.shape[1]),'f4'); np.add.at(X,(o,j),mw); np.add.at(X,(o,i),-mw); H=X@W.T    # holder x day
            tot=tot+H.sum(0); netpos=netpos+np.maximum(H,0).sum(0)
        d=w.index; f=F.reindex(d); b=f['TCR Uplift']/(1-f['TCR Funding Percentage']); k=(f['TCR Funding Percentage']<.98).values
        out.append(dict(m=str(m),days=int(k.sum()),implied=b[k].sum()/1e6,all_holders=np.sum(np.broadcast_to(tot,len(d))[k])/1e6,net_positive=np.sum(np.broadcast_to(netpos,len(d))[k])/1e6))
o=pd.DataFrame(out); o['y']=o.m.str[:4]; g=o.groupby('y')[['days','implied','all_holders','net_positive']].sum(); g['r_all']=g.all_holders/g.implied; g['r_pos']=g.net_positive/g.implied; print(g.round(2).to_string()); print(o.tail(8).round(1).to_string()); o.round(2).to_csv('/home/user/power-strategies/power-desk-search/phase2/auctions_new/results/spp_funding_check.csv',index=False)
