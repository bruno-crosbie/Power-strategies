"""publication stamps of SPP auction files, 2014-2024 only (file dates, no prices)"""
import sys; sys.path.insert(0,'/home/user/desk/phase2/auctions_new/src')
from spp_ls import ls
import pandas as pd,re
R=[]
for a in ls('tcr-auction-historical-results','/'):
    y=int(a['path'][1:5])
    if y>2024 or 'Interim' in a['path']: continue
    for x in ls('tcr-auction-historical-results',a['path']) or []:
        m=re.search(r'Round[_ ](\d)',x['name'],re.I); k=re.match(r'\d{4}_(Annual|Monthly)_(?:TCR_)?Auction_(\d\d)',x['name'])
        R.append(dict(auc=f'{y}-'+('06' if k[1]=='Annual' else k[2]),rnd=int(m[1]) if m else 1,kind='price' if 'PRICE' in x['name'] else 'constraint' if 'BINDING' in x['name'] else 'award',stamp=x['modified']))
d=pd.DataFrame(R); d['stamp']=pd.to_datetime(d.stamp); d.to_csv('/home/user/desk/phase2/auctions_new/spp/stamps.csv',index=False)
w=d.pivot_table(index='auc',columns=['rnd','kind'],values='stamp',aggfunc='min')
t=w[w[(2,'price')].notna()] ; early=(t[(1,'award')]<t[(2,'price')]-pd.Timedelta(days=2)); ep=(t[(1,'price')]<t[(2,'price')]-pd.Timedelta(days=2))
print('two-round months',len(t),'round1 price early',ep.sum(),'round1 awards early',early.sum()); g=pd.DataFrame(dict(a=early,p=ep)).groupby(t.index.str[:4]).agg(['sum','count']); print(g)
print(t[~early].assign(x=0).iloc[:,[0,2,3]].to_string()[:3500])
