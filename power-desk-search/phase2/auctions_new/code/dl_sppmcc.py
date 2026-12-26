"""SPP day-ahead congestion: yearly zip -> on/off-peak sums per settlement location and day. Zip deleted after parsing."""
import sys,os,io,zipfile,re; sys.path[:0]=['/home/user/power-strategies/power-desk-search/common','/home/user/desk/phase2/auctions_new/src']
from spp_get import g
import pandas as pd, numpy as np
B='/home/user/desk/phase2/auctions_new/spp'
def nerc(y):
    ts=lambda m,d: pd.Timestamp(y,m,d)+pd.Timedelta(days=int(pd.Timestamp(y,m,d).weekday()==6))
    pick=lambda a,b,w:[d for d in pd.date_range(f"{y}-{a}",f"{y}-{b}") if d.weekday()==w]
    return {ts(1,1),ts(7,4),ts(12,25),pick("05-25","05-31",0)[-1],pick("09-01","09-07",0)[0],pick("11-22","11-28",3)[0]}
for y in map(int,sys.argv[1:]):
    assert y<=2024
    if os.path.exists(f'{B}/mcc/{y}.parquet'): continue
    z=f'{B}/{y}.zip'; g('da-lmp-by-settlement-location',f'/{y}/{y}.zip',z)
    Z=zipfile.ZipFile(z); H=nerc(y); base,rep,pat={}, {}, {}
    for n in Z.namelist():
        pat.setdefault(re.sub(r'\d','9',n),n)
        b=n.split('/')[-1]; m=re.match(r'DA-LMP-SL-(\d{8})0100\.csv$',b)
        if m: base[m.group(1)]=n
        m=re.match(r'DAMKT-LMP-SL-(\d{12})-(R.*)\.csv$',b)
        if m: rep.setdefault(m.group(1),[]).append((m.group(2),n))
    print(y,'base days',len(base),'repriced hours',len(rep)); print('  ',list(pat.values()),flush=True)
    def rd(n):
        x=pd.read_csv(Z.open(n)); x.columns=[c.strip() for c in x.columns]
        t=pd.to_datetime(x['Interval']); sl=[k for k in x if k.lower().replace(' ','') in('settlementlocation','settlementlocationname')][0]
        return pd.DataFrame(dict(t=t,g=(x['GMTIntervalEnd'].astype(str) if 'GMTIntervalEnd' in x else t.astype(str)).values,n=x[sl].str.strip(),v=x['MCC'].astype('float32')))
    bydayrep={}
    for h,v in rep.items():
        t=pd.Timestamp(f'{h[:4]}-{h[4:6]}-{h[6:8]} {h[8:10]}:00'); bydayrep.setdefault((t-pd.Timedelta(hours=1)).strftime('%Y%m%d'),[]).append(sorted(v)[-1][1])
    out=[]
    for k in sorted(base):
        x=rd(base[k])
        if k in bydayrep: x=pd.concat([x]+[rd(n) for n in bydayrep[k]])
        x=x.drop_duplicates(['g','n'],keep='last')
        he=x.t.dt.hour.where(x.t.dt.hour>0,24); d=(x.t-pd.Timedelta(hours=1)).dt.normalize()
        on=(he>=7)&(he<=22)&(d.dt.weekday<5)&~d.isin(H)
        out.append(pd.DataFrame(dict(d=d,cls=np.where(on,'ON','OFF'),n=x.n,v=x.v)).groupby(['d','cls','n']).v.agg(['sum','count']).reset_index())
    o=pd.concat(out); o=o.groupby(['d','cls','n'],as_index=False)[['sum','count']].sum(); o=o[o.d.dt.year==y]; o['sum']=o['sum'].astype('float32'); o['count']=o['count'].astype('int16')
    o['cls']=o.cls.astype('category'); o['n']=o.n.astype('category'); o.to_parquet(f'{B}/mcc/{y}.parquet'); 
    nd=o.d.nunique(); print('no GMT column: local time used as key') if y==2014 else None; print(y,len(o),nd,o.d.min(),o.d.max(),o.groupby(['d','cls'],observed=True)['count'].max().unstack().sum(1).value_counts().to_dict(),flush=True)
    if nd>=(pd.Timestamp(y+1,1,1)-pd.Timestamp(max(y,2014),1 if y>2014 else 3,1)).days: os.remove(z)
    else: print('  missing days, zip kept',flush=True)
