import pandas as pd,numpy as np,sys
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common')
from desk import nw_t
z=pd.read_parquet('px/feat.parquet'); z=z[z.days==1]; j=pd.read_parquet('px/caiso_h.parquet'); j=j[j.he.between(7,22)]
for h in ['sp15','np15']:
    g=j.groupby('d').agg(f=(h,'mean'),n=(h,'count')); g=g[g.n==16].f
    q=z[z.h==h].drop_duplicates('d0').set_index('d0').sort_index(); q['f']=g.reindex(q.index); q=q.dropna(subset=['f'])
    cal=pd.date_range(q.index.min(),q.index.max())
    for c in [0,1,2,4]:
        i=q.da>q.hi+c; p=(q.da-q.f)[i]; a=p.reindex(cal,fill_value=0)
        print(h,c,'n',i.sum(),'gross/MWh',round(p.mean(),2),'t',round(nw_t(a),2),{y:round(v,2) for y,v in p.groupby(p.index.year).mean().items()},'ex5',round((p.sum()-p.nlargest(5).sum())/len(p),2),'t less 1.2',round(nw_t((p-1.2).reindex(cal,fill_value=0)),2))
