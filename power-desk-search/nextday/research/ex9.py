import pandas as pd,numpy as np,sys
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common')
from desk import nw_t
j=pd.read_parquet('px/caiso_h.parquet').reset_index().dropna(subset=['sp15_s','np15_s']); j['x']=j.sp15_s-j.np15_s
print(j.pivot_table(index='he',columns='y',values='x').round(1).to_string())
print(j.pivot_table(index='he',columns=j.t.dt.quarter,values='x').round(1).to_string())
def show(n,q,c=.3):
    g=q.groupby('d').x.agg(['sum','size']); s=(g['sum']-c*g['size'])/g['size'].mean(); a=pd.date_range(s.index.min(),s.index.max()); s=s.reindex(a,fill_value=0)
    print(n,'t',round(nw_t(s),2),{y:(round(v.mean(),2),round(nw_t(v),1)) for y,v in s.groupby(s.index.year)},'ex5',round((s.sum()-s.nlargest(5).sum())/len(s),2),'top',s.nlargest(3).round(0).to_dict())
for n,k in [('all',range(1,25)),('solar9-16',range(9,17)),('10-15',range(10,16)),('8-17',range(8,18)),('night',[1,2,3,4,5,6,23,24]),('eve',range(17,23))]: show(n,j[j.he.isin(k)])
