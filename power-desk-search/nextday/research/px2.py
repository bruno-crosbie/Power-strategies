import pandas as pd,glob
def rd(f):
    k=[i for i,l in zip(range(40),open(f,errors="replace")) if l.startswith("UTC")][0]
    return pd.read_csv(f,skiprows=k,low_memory=False)
S={'pjm':('Western Hub LMP','pjmw'),'miso':('Indiana Hub LMP','indy'),'isone':('Internal Hub LMP','mass')}
o=[]
for i,(c,h) in S.items():
    for m in ['da','rt']:
        for f in sorted(glob.glob(f'raw/eia/{i}_lmp_{m}_hr_hubs_*.csv')):
            d=rd(f); 
            o.append(pd.DataFrame({'h':h,'m':m,'t':pd.to_datetime(d['Local Timestamp '+[k for k in d.columns if 'Interval Beginning' in k][0].split('Local Timestamp ')[1]]),'utc':pd.to_datetime(d.iloc[:,0]),'p':pd.to_numeric(d[c],errors='coerce')}))
for f in sorted(glob.glob('raw/eia/caiso_lmp_da_hr_zones_*.csv')):
    d=rd(f)
    for c,h in [('NP-15 LMP','np15'),('SP-15 LMP','sp15')]:
        o.append(pd.DataFrame({'h':h,'m':'da','t':pd.to_datetime(d.iloc[:,1]),'utc':pd.to_datetime(d.iloc[:,0]),'p':pd.to_numeric(d[c],errors='coerce')}))
for f in sorted(glob.glob('raw/eia/caiso_lmp_rt_5min_zones_*.csv')):
    d=rd(f)
    for c,h in [('NP-15 LMP','np15'),('SP-15 LMP','sp15')]:
        t=pd.to_datetime(d.iloc[:,1]).dt.floor('h'); u=(pd.to_datetime(d.iloc[:,0])-pd.Timedelta('5min')).dt.floor('h')+pd.Timedelta('1h')
        e=pd.DataFrame({'h':h,'m':'rt','t':t,'utc':u,'p':pd.to_numeric(d[c],errors='coerce')}).groupby(['h','m','t','utc'],as_index=False).p.mean(); o.append(e)
d=pd.concat(o).drop_duplicates(['h','m','utc']); d.to_parquet('px/eia_h.parquet')
g=d.assign(ym=d.t.dt.to_period('Q')).pivot_table(index='ym',columns=['h','m'],values='p',aggfunc='count'); print(g.to_string())
# check isone alignment vs workbook
a=pd.read_parquet('px/isone_h.parquet'); 
e=d[(d.h=='mass')]
for m in ['da','rt']:
    b=e[e.m==m].copy(); b['date']=b.t.dt.normalize(); b['he']=b.t.dt.hour+1
    z=b.merge(a,on=['date','he']); z=z[z.date.dt.year==2022]
    print(m,len(z),(z.p-z[m]).abs().mean(), z.p.corr(z[m]), z.p.shift(1).corr(z[m]), z.p.shift(-1).corr(z[m]))
