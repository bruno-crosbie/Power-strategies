import sys; sys.path.insert(0,'/home/user/desk/phase2/auctions_new/src')
from ver import *
R0='/home/user/power-strategies/power-desk-search/'; O=R0+'phase2/auctions_new/results/'
S={}
for n,f in {**{f'spp_{k}':O+f'monthly_booknet_{k}.csv' for k in ('ne_book','ne_forward','ca_follow')},**{f'miso_{k}':O+f'transfer_miso_{k}.csv' for k in ('ne_book','ne_forward','ca_follow')},'spp_crowd':O+'monthly_spp_crowd.csv','NewEngland_book':R0+'results/ne_ftr_book_search.csv','NewEngland_forward':R0+'results/ne_ftr_forward_search.csv','California_follow':R0+'results/crr_follow_search.csv'}.items():
    x=pd.read_csv(f,index_col=0,parse_dates=True); S[n]=(x.gross-x.cost) if 'gross' in x else x.iloc[:,-1]; print(n,list(x.columns)[:5],x.index.min().date(),x.index.max().date()) if 'NewE' in n or 'Cal' in n else 0
S=pd.DataFrame(S); C=S.corr(min_periods=12); n=S.notna().astype(int); N=n.T@n; k=['NewEngland_book','NewEngland_forward','California_follow']; print(C[k].round(2).to_string()); C[k].join(N[k].add_suffix('_months')).round(3).to_csv(O+'correlation_with_first_phase.csv')
x=pd.read_parquet('spp/transfer/ne.parquet'); x=x[x.rule=='forward'].copy(); x['net']=x.gross-x.cost; x['prod']=x.month.astype(str).str[5:]+'_n'+x.n.astype(str); x['side']=np.where(x.price>0,'positive price','zero or negative price'); x['raw']=np.where(x.fill,x.mw*(x.pay-x.price),0); x['yr']=x.auction.astype(str).str[:4]
r=pd.concat([x.groupby(c)[['net','raw','mwh']].sum().rename_axis('bucket').reset_index().assign(cut=c) for c in ('prod','side','cls','yr')]); r['net_per_mwh']=r.net/r.mwh; print(r.round(3).to_string()); r.to_csv(O+'spp_forward_by_bucket.csv',index=False)
print('mw held',(x[x.fill].groupby('dm').mw.sum()).describe().round(0).to_dict()); p=x[x.fill].groupby(['src','snk']).net.sum().sort_values(); print(p.head(3).round(0),p.tail(3).round(0),'top10 share',p.tail(10).sum()/p.sum()); 
