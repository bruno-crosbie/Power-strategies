import sys; sys.path.insert(0,'/home/user/desk/phase2/auctions_new/src')
from ver import *
mk=T.Market('spp').load(day_cut='2021-12-31'); D=T.ne_data(mk); d=prep('spp/panel_2021-12.parquet'); F,L='2015-06','2021-12'; al=np.ones(len(d),bool); m30=(d.r30-d.ref-d.cost0); mar=((.5*d.r30+.5*d.p12)-d.ref-d.cost0); z=lambda v:v/(d.s12+.3)
report('P1 crowd>=5',book(d,D,(d.nh>=5),z(mar)),F,L,'paths bought by 5+ traders last month')
report('P2 crowd>=5, recent>price',book(d,D,(d.nh>=5)&(m30>0),z(m30)),F,L,'and last 30 days above round 1 price')
report('P3 crowd>=3, recent>price',book(d,D,(d.nh>=3)&(m30>0),z(m30)),F,L)
report('P4 crowd>=3, recent and year>price',book(d,D,(d.nh>=3)&(m30>0)&(d.p12>d.ref),z(mar)),F,L)
report('P5 any path, recent and year>price',book(d,D,(m30>0)&(d.p12-d.ref-d.cost0>0),z(mar)),F,L)
report('P6 counterflow, crowd>=2, recent>price',book(d,D,(d.nh>=2)&(d.ref<-.2)&(m30>0),z(m30)),F,L)
p=walk(d); np.save('spp/p_ridge.npy',p); q=p-d.cost0
report('P7 ridge margin>0 top60',book(d,D,(q>0).values,q/(d.s12+.3)),'2017-01',L,'walk-forward')
report('P8 ridge margin>0.1 top30',book(d,D,(q>.1).values,q/(d.s12+.3),top=30),'2017-01',L)
report('P9 ridge crowd>=3 margin>0',book(d,D,((q>0)&(d.nh>=3)).values,q/(d.s12+.3)),'2017-01',L)
