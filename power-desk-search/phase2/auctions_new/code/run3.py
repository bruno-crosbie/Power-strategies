import sys; sys.path.insert(0,'/home/user/desk/phase2/auctions_new/src')
from ver import *
mk=T.Market('spp').load(day_cut='2021-12-31'); D=T.ne_data(mk); d=prep('spp/panel_2021-12.parquet'); d=d[d.p12.notna()].reset_index(drop=True)
F,L='2015-06','2021-12'; m30=d.r30-d.ref-d.cost0; mar=.5*d.r30+.5*d.p12-d.ref-d.cost0; z=lambda v:v/(d.s12+.3)
report('P19 crowd>=5, bid 15% under round 1',book(d,D,(d.nh>=5),z(mar),room=-.15),F,L,'patient limit')
report('P20 any path, value>price, bid 15% under',book(d,D,(m30>0)&(d.p12-d.ref-d.cost0>0),z(mar),room=-.15),F,L,'patient limit')
report('P21 crowd>=5, October to May',book(d,D,(d.nh>=5)&d.r1.notna(),z(mar)),F,L,'months with a round 1 price')
report('P22 P1 top 20, 50 MW',book(d,D,(d.nh>=5),z(mar),top=20,risk=10000.,cap=50.),F,L,'fewer, larger')
p=walk(d,'gbm'); q=p-d.cost0
report('P23 trees margin>0 crowd>=3',book(d,D,((q>0)&(d.nh>=3)).values,q/(d.s12+.3)),'2017-01',L,'walk-forward')
report('P24 trees margin>0.1 top30',book(d,D,(q>.1).values,q/(d.s12+.3),top=30),'2017-01',L,'walk-forward')
