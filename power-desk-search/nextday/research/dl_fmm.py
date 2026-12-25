from lib0 import *
import pandas as pd,io,zipfile
o=[]
for y in range(2020,2025):
    for q in range(1,5):
        b=desk.get(f'https://www.eia.gov/electricity/wholesalemarkets/csv/caiso_lmp_rt_15min_zones_{y}Q{q}.csv',tries=2)
        if b is None or b[:15].startswith(b'<!'): print(y,q,'none'); continue
        k=[i for i,l in enumerate(b.split(b'\n',40)) if l.startswith(b'UTC')][0]
        d=pd.read_csv(io.BytesIO(b),skiprows=k)
        u=(pd.to_datetime(d.iloc[:,0])-pd.Timedelta('15min')).dt.floor('h'); t=pd.to_datetime(d.iloc[:,1]).dt.floor('h')
        e=pd.DataFrame({'utc':u,'t':t,'np15':pd.to_numeric(d['NP-15 LMP'],errors='coerce'),'sp15':pd.to_numeric(d['SP-15 LMP'],errors='coerce')})
        g=e.groupby(['utc','t']).agg(np15=('np15','mean'),sp15=('sp15','mean'),n=('sp15','count')).reset_index(); o.append(g); print(y,q,len(g),g.n.mean())
f=pd.concat(o).drop_duplicates('utc'); f.to_parquet('px/fmm.parquet')
b=desk.get('http://oasis.caiso.com/oasisapi/SingleZip?resultformat=6&queryname=PRC_RTPD_LMP&version=1&market_run_id=RTPD&node=TH_SP15_GEN-APND&startdatetime=20240601T07:00-0000&enddatetime=20240602T07:00-0000')
z=zipfile.ZipFile(io.BytesIO(b)); d=pd.read_csv(z.open(z.namelist()[0])); d=d[d.LMP_TYPE=='LMP']; 
c=[k for k in d.columns if k in('MW','PRC','VALUE')][0]; d['utc']=pd.to_datetime(d.INTERVALSTARTTIME_GMT).dt.tz_localize(None).dt.floor('h')
m=d.groupby('utc')[c].mean().rename('o').to_frame().join(f.set_index('utc').sp15); print(m.head(8)); print((m.o-m.sp15).abs().max())
