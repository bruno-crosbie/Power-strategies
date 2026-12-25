"""Hourly SPP hub table; checks 1 to 20 June 2025 against the EIA copy. Prints nothing about later prices."""
import pandas as pd
d=pd.read_parquet('/tmp/us/spp/new.parquet');H=[c for c in d if c.startswith('HE') and len(c)==4]
x=d.melt(['Date','Settlement Location Name','k'],H,'he','p').dropna(subset=['p']);x['p']=pd.to_numeric(x.p,errors='coerce')
P=pd.read_pickle('/tmp/us/prices.pkl')['SPP']
t=(pd.to_datetime(x.Date)+pd.to_timedelta(x.he.str[2:].astype(int)-1,unit='h')).dt.tz_localize('UTC').dt.tz_convert('America/Chicago');x['date']=t.dt.normalize().dt.tz_localize(None);x['h']=t.dt.hour;x['hub']=x['Settlement Location Name'].map({'SPPNORTH_HUB':'North Hub LMP','SPPSOUTH_HUB':'South Hub LMP'})
n=x.groupby(['date','h','hub','k']).p.mean().unstack().dropna().reset_index();n['m']='SPP';n=n[n.date>='2025-06-01']
for u,g in n[n.date<='2025-06-20'].groupby('hub'):
    a=g.set_index(['date','h']);print(u,len(g),'da diff',(a.da-P['da',u]).abs().mean().round(3),'rt diff',(a.rt-P['rt',u]).abs().mean().round(3))
n.to_parquet('/tmp/us/spp_new.parquet');print(n.shape,n.date.min(),n.date.max(),n.date.nunique())
