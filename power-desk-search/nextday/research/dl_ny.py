from lib0 import *
import pandas as pd,zipfile,io,os
from concurrent.futures import ThreadPoolExecutor
def f(m):
    u=f'http://mis.nyiso.com/public/csv/damlbmp/{m}01damlbmp_zone_csv.zip'
    try:
        b=desk.get(u)
        if b is None: return m,None
        z=zipfile.ZipFile(io.BytesIO(b)); o=[]
        for n in z.namelist():
            d=pd.read_csv(z.open(n)); d.columns=[c.strip().strip('"') for c in d.columns]
            t=pd.to_datetime(d['Time Stamp']); 
            e=pd.DataFrame({'d':t.dt.normalize(),'hb':t.dt.hour,'z':d['Name'].str.strip(),'p':pd.to_numeric(d['LBMP ($/MWHr)'],errors='coerce'),'c':pd.to_numeric(d[[c for c in d.columns if 'Congestion' in c][0]],errors='coerce')}); o.append(e)
        return m,pd.concat(o)
    except Exception as e: return m,str(e)[:100]
M=[f'{y}{k:02d}' for y in range(2003,2025) for k in range(1,13)]
o=[]
with ThreadPoolExecutor(4) as ex:
    for m,r in ex.map(f,M):
        if isinstance(r,pd.DataFrame): o.append(r)
        else: print(m,r)
d=pd.concat(o); q=d[d.hb.between(7,22)].groupby(['d','z']).p.agg(['mean','count']).reset_index(); q=q[q['count']>=16]
w=q.pivot_table(index='d',columns='z',values='mean'); w.to_parquet('px/ny.parquet'); print(w.shape,w.tail(2).to_string())
