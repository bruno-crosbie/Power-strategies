import pandas as pd,numpy as np,sys
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common')
from desk import nw_t
j=pd.read_parquet('px/caiso_h.parquet').dropna(subset=['sp15_s','np15_s']); N=[1,2,3,4,5,6,23,24]
g=j[j.he.isin(N)].groupby('d')[['sp15_s','np15_s']].mean().mean(axis=1)
def rep(n,s,c,mask=None):
    v=s-c; v=v if mask is None else v[mask]; v=v.reindex(pd.date_range(s.index.min(),s.index.max()),fill_value=0)
    a=v['2023':]; print(n,'t',round(nw_t(v),2),{y:(round(x.mean(),2),round(nw_t(x),1)) for y,x in v.groupby(v.index.year)},'| 23-24 t',round(nw_t(a),2))
R={2020:.5,2021:.97,2022:1.09,2023:1.76,2024:.32}
for m in [0,1,1.5,2]:
    c=pd.Series([.16+m*R[y] for y in g.index.year],index=g.index); rep(f'off-peak 7x8, uplift x{m}',g,c); rep(f'  Sat-Sun-Mon flow only x{m}',g,c,g.index.dayofweek.isin([5,6,0]))
R[2020]=.97; w=g[g.index.dayofweek.isin([5,6,0])]; full=pd.date_range(g.index.min(),g.index.max())
for nme,s in [('7x8 every day',g),('7x8 SatSunMon',w)]:
    c=pd.Series([.16+R[y] for y in s.index.year],index=s.index)
    for k in [1,2]:
        v=(s-k*c); a=v.reindex(full,fill_value=0); print('SUM',nme,'cost x',k,'net/MWh traded',round(v.mean(),2),'t',round(nw_t(a),2),'2023-24',round(v['2023':].mean(),2),round(nw_t(a['2023':]),2),'by year',v.groupby(v.index.year).mean().round(2).to_dict(),'gross',s.groupby(s.index.year).mean().round(2).to_dict())
