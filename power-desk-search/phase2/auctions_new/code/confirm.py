import sys; sys.path.insert(0,'/home/user/desk/phase2/auctions_new/src')
from ver import *
mk=T.Market('spp').load(); D=T.ne_data(mk); OUT='/home/user/power-strategies/power-desk-search/phase2/auctions_new/results/'
a=pd.read_parquet('spp/panel_2021-12.parquet'); b=pd.read_parquet('spp/panel_2024-12.parquet'); pd.concat([a,b]).to_parquet('spp/panel_full.parquet'); d=prep('spp/panel_full.parquet'); d=d[d.p12.notna()].reset_index(drop=True)
m30=d.r30-d.ref-d.cost0; mar=.5*d.r30+.5*d.p12-d.ref-d.cost0; z=lambda v:v/(d.s12+.3)
for n,s,k in (('spp_crowd',d.nh>=5,z(mar)),('spp_crowd_recent',(d.nh>=5)&(m30>0),z(m30))):
    o=book(d,D,s,k); o.to_parquet(f'spp/orders_{n}.parquet'); v=o[o.m>='2022']; report('CONFIRM '+n,v,'2022-01','2024-12','frozen, opened once')
    r=report('POOLED '+n,o,'2015-06','2024-12','search and confirmation pooled'); r.to_csv(OUT+f'monthly_{n}.csv',index_label='month')
