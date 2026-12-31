"""Funding cut taken on the book's daily net payout instead of on each path. Sensitivity, not a new score."""
import sys; sys.path.insert(0,'/home/user/desk/phase2/auctions_new/src')
from ver import *
mk=T.Market('spp').load(); O='/home/user/power-strategies/power-desk-search/phase2/auctions_new/results/'
_fr=pd.read_parquet('spp/fundrule.parquet').set_index('d'); SC=(_fr.uplift/(_fr.rate*_fr.pathpos)).where(_fr.rate>.005).clip(0,1); SC=SC[SC.index<'2024-12-01'].reindex(mk.daily['ON'].index); SC=SC.fillna(SC.groupby(SC.index.year).transform('median')).fillna(SC.median())
def back(o,scaled=False):
    """dollars to add back per month: path-level cut less book-level cut"""
    r={}
    for m,g in o.groupby('dm'):
        p=pd.Period(m,'M'); B=None; path=0.
        for c,h in g.groupby('cls'):
            w=mk.daily[c]; w=w[(w.index>=p.start_time)&(w.index<=p.end_time)]; ix=pd.Index(w.columns.astype(str)); V=np.c_[np.nan_to_num(w.values),np.zeros(len(w))]; z=V[:,ix.get_indexer(h.snk)]-V[:,ix.get_indexer(h.src)]
            miss=(ix.get_indexer(h.snk)<0)|(ix.get_indexer(h.src)<0); z[:,miss]=0; f=mk.fund.reindex(w.index).fillna(mk.fund.mean()).values; q=h.mw.values
            u=((1-f)[:,None]*np.maximum(z,0)*q).sum(1); path+=(u*(1-SC.reindex(w.index).values)).sum() if scaled else u.sum(); b=pd.Series(z@q,w.index); B=b if B is None else B.add(b,fill_value=0); F=f
        r[str(p)]=path if scaled else path-((1-F)*np.maximum(B.values,0)).sum()
    return pd.Series(r)
R=[]
def rep(n,base,o,first,last):
    k=back(o).reindex(base.index.strftime('%Y-%m')).fillna(0).values; v=base.copy(); v['gross']+=k; w_=base.copy(); w_['gross']+=back(o,True).reindex(base.index.strftime('%Y-%m')).fillna(0).values
    v.to_csv(O+f'monthly_booknet_{n}.csv',index_label='month') if n in('ne_forward','ne_book','ca_follow') else None
    for lab,x in (('path, as planned',base),('path, scaled to published total',w_),('holder net',v)):
        s=desk.score(x,lags=1,best=1,freq='MS'); q=x[x.index>='2022']; t2=desk.nw_t(q.gross-q.cost,1); R.append(dict(rule=n,funding_cut_on=lab,net_k=s['net']/1e3,t=s['t'],net_per_mwh=s['net_per_mwh'],half1_k=s['half1']/1e3,half2_k=s['half2']/1e3,double_cost_k=s['net_double_cost']/1e3,ex_best_k=s['net_ex_best']/1e3,net_2015_21_k=(x.gross-x.cost)[x.index<'2022'].sum()/1e3,net_2022_24_k=(q.gross-q.cost).sum()/1e3,t_2022_24=t2))
        print(*[round(float(b),2) if not isinstance(b,str) else b for b in R[-1].values()],sep=' | ',flush=True)
f,l='2015-06','2024-12'
x=pd.read_parquet('spp/transfer/ne.parquet'); y=x[x.fill]; rep('ne_book',T.monthly(x,f,l),y,f,l); rep('ne_forward',T.monthly(x[x.rule=='forward'],f,l),y[y.rule=='forward'],f,l)
x=pd.read_parquet('spp/transfer/ca.parquet'); rep('ca_follow',T.monthly(x,f,l),x[x.fill],f,l); x=pd.read_parquet('spp/transfer/ca_noimpact.parquet'); rep('ca_follow_noimpact',T.monthly(x,f,l),x[x.fill],f,l)
for n in ('spp_crowd','spp_crowd_recent','p22'):
    o=pd.read_parquet(f'spp/orders_{n}.parquet'); rep(n,pnl(o,f,l),o[o.fill].assign(dm=lambda v:v.m,mw=lambda v:v.q),f,l)
pd.DataFrame(R).round(3).to_csv(O+'funding_sensitivity.csv',index=False)
