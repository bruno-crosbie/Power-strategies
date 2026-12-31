import sys; sys.path.insert(0,'/home/user/desk/phase2/auctions_new/src')
from ver import *
mk=T.Market('miso').load(); D=T.ne_data(mk); d=prep('miso/panel_2024-12.parquet'); d=d[d.p12.notna()].reset_index(drop=True); m30=d.r30-d.ref-d.cost0; mar=.5*d.r30+.5*d.p12-d.ref-d.cost0; z=lambda v:v/(d.s12+.3)
for n,s,k in (('spp_crowd in MISO',d.nh>=5,z(mar)),('spp_crowd_recent in MISO',(d.nh>=5)&(m30>0),z(m30))): report(n,book(d,D,s,k),'2023-02','2024-12','check only; 5% funding cut assumed')
