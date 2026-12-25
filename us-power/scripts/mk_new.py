"""Prices after 23 June 2025 for five markets in the same layout. Checks the June 2025 overlap; prints no result on later prices."""
import pandas as pd,numpy as np
P=pd.read_pickle('/tmp/us/prices.pkl');o=[pd.read_parquet('/tmp/us/ercot_new.parquet')]
n=pd.read_parquet('/tmp/us/ny/new.parquet');Z={'N.Y.C.':'J - New York City LMP','CENTRL':'C - Central LMP','LONGIL':'K - Long Island LMP','WEST':'A - West LMP','HUD VL':'G - Hudson Valley LMP'}
n=n[n.zone.isin(Z)];n['hub']=n.zone.map(Z);n['date']=n.ts.dt.normalize();n['h']=n.ts.dt.hour
x=n.groupby(['date','h','hub','k']).p.mean().unstack().dropna().reset_index();x['m']='NYISO';o.append(x)
q=pd.read_parquet('/tmp/us/mi/new.parquet');Z={'ARKANSAS.HUB':'Arkansas Hub LMP','ILLINOIS.HUB':'Illinois Hub LMP','INDIANA.HUB':'Indiana Hub LMP','LOUISIANA.HUB':'Louisiana Hub LMP','MICHIGAN.HUB':'Michigan Hub LMP','MINN.HUB':'Minnesota Hub LMP','TEXAS.HUB':'Texas Hub LMP'};q=q[q.hub.isin(Z)];q['hub']=q.hub.map(Z)
x=q.groupby(['date','h','hub','k']).p.mean().unstack().dropna().reset_index();x['m']='MISO';o.append(x)
c=pd.read_parquet('/tmp/us/ca/new.parquet');t=pd.to_datetime(c.ts,utc=True).dt.tz_convert('America/Los_Angeles');c['date']=t.dt.normalize().dt.tz_localize(None);c['h']=t.dt.hour;c['hub']=c.node.map({'TH_SP15_GEN-APND':'SP-15 LMP','TH_NP15_GEN-APND':'NP-15 LMP'})
x=c.groupby(['date','h','hub','k']).p.mean().unstack().dropna().reset_index();x['m']='CAISO';o.append(x)
i=pd.read_parquet('/tmp/us/isone_all.parquet').reset_index();i.columns=['date','h','da','rt'];i=i[i.date>='2025-06-01'];i['m']='ISONE';i['hub']='Internal Hub LMP';o.append(i)
N=pd.concat(o)[['m','hub','date','h','da','rt']];N=N[N.date>='2025-06-01']
for (m,u),g in N[N.date<='2025-06-20'].groupby(['m','hub']):
    a=g.set_index(['date','h']);d=(a.da-P[m]['da',u]).dropna().abs();r=(a.rt-P[m]['rt',u]).dropna().abs();print(m,u,len(d),'da diff',round(d.mean(),3),'rt diff',round(r.mean(),3))
print(N.groupby('m').agg(rows=('h','size'),last=('date','max'),days=('date','nunique')));N.to_parquet('/tmp/us/new_prices.parquet')
