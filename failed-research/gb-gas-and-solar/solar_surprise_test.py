import pandas as pd,numpy as np,pyarrow.csv as pc
P='/mnt/project-files/remit/data/';L='Europe/London'
cols=['DATE_GMT','TIME_GMT','EMBEDDED_SOLAR_FORECAST','EMBEDDED_SOLAR_CAPACITY','Forecast_Datetime']
def rd(f):
    d=pc.read_csv(f,convert_options=pc.ConvertOptions(include_columns=cols,column_types={c:'string' for c in cols})).to_pandas()
    d.columns=['d','h','f','cap','p']
    d['t']=pd.to_datetime(d.d.str[:10]+' '+d.h.str[:5],utc=True,errors='coerce');d['p']=pd.to_datetime(d.p.str[:19],utc=True,errors='coerce')
    d['f']=pd.to_numeric(d.f,errors='coerce');d['cap']=pd.to_numeric(d.cap,errors='coerce')
    d=d.dropna(subset=['t','p','f']);d=d[(d.t-d.p<pd.Timedelta(hours=48))&(d.t.dt.hour.between(8,17))]
    loc=d.t.dt.tz_convert(L).dt.tz_localize(None).dt.normalize()
    cut=(loc-pd.Timedelta(hours=15)).dt.tz_localize(L).dt.tz_convert('UTC')   # 09:00 London, day before
    return d[d.p<=cut].sort_values('p').drop_duplicates('t',keep='last')[['t','f','cap','p']]
f=pd.concat([rd('f24.csv'),rd('f25.csv')]).sort_values('p').drop_duplicates('t',keep='last').set_index('t')
q=[]
for n in('d24','d25'):
    x=pd.read_csv(n+'.csv');b=pd.to_datetime(x.SETTLEMENT_DATE,format='%d-%b-%Y' if n=='d24' else '%Y-%m-%d')
    b=b.dt.tz_localize(L).dt.tz_convert('UTC')+pd.to_timedelta((x.SETTLEMENT_PERIOD-1)*30,unit='m')
    q.append(pd.DataFrame({'t':b,'o':x.EMBEDDED_SOLAR_GENERATION,'ocap':x.EMBEDDED_SOLAR_CAPACITY,'nd':x.ND}))
o=pd.concat(q).drop_duplicates('t').set_index('t')
# forecast rows: TIME_GMT is period end or start? check which alignment fits best
for s in(-30,0,30):
    g=f.f.copy();g.index=g.index+pd.Timedelta(minutes=s);j=pd.concat([g,o.o],axis=1,join='inner').dropna();print('shift',s,'MAE',round((j.o-j.f).abs().mean()),'corr',round(j.corr().iloc[0,1],4),len(j))
import sys
S=int(sys.argv[1]) if len(sys.argv)>1 else -30
f.index=f.index+pd.Timedelta(minutes=S)
j=f.join(o,how='inner').dropna()
j['e']=j.o-j.f
j['m']=j.index.month;j['y']=j.index.year
day=j[(j.index.hour>=9)&(j.index.hour<15)]
print('lead hours',((day.index.to_series()-day.p).dt.total_seconds()/3600).describe().round(1).to_dict())
print(day.groupby([day.y,(day.m-1)//3+1]).agg(out=('o','mean'),fc=('f','mean'),bias=('e','mean'),cap_out=('ocap','mean'),cap_fc=('cap','mean')).round(0))
print('ratio out/fc',day.o.sum()/day.f.sum(),'ratio caps',day.ocap.mean()/day.cap.mean())
adj=day.f*day.ocap/day.cap
print('MAE raw',day.e.abs().mean().round(),'MAE capacity-scaled',(day.o-adj).abs().mean().round(),'bias scaled',(day.o-adj).mean().round())
da=pd.read_csv('da.csv');da['t']=pd.to_datetime(da.Date+' '+da['Delivery Period'].str[:5],utc=True);da=da.drop_duplicates('t').set_index('t').Price
mid=pd.read_parquet(P+'hh_features.parquet').set_index('t')[['mid','ssp','wind_fc']]
fu=pd.read_parquet('/tmp/g/fuel.parquet');fu['t']=pd.to_datetime(fu.startTime,utc=True);wo=fu[fu.fuelType=='WIND'].drop_duplicates('t',keep='last').set_index('t').generation.rename('wo')
k=day.join(mid).join(wo);k['da']=da.reindex(k.index.floor('h')).values;k=k.dropna()
k['s']=k.mid-k.da;k['s2']=k.ssp-k.da;k['we']=k.wo-k.wind_fc;k['g']=k.index.normalize()
D=k.groupby('g')[['s','s2','e','we','da','f']].mean();print('days',len(D))
def ols(y,X,n):
    X=np.column_stack([np.ones(len(X)),X]);b=np.linalg.lstsq(X,y,rcond=None)[0];r=y-X@b;I=np.linalg.inv(X.T@X);V=I@((X*r[:,None]).T@(X*r[:,None]))@I
    print(n,'b',b[1:].round(2),'t',(b/np.sqrt(np.diag(V)))[1:].round(2),'R2',round(1-r.var()/y.var(),3))
for nm,z in(('all',D),('2024',D[:'2024']),('2025',D['2025':]),('Mar-Sep',D[D.index.month.isin(range(3,10))])):
    ols(z.s.values,z[['e','we']].values/1e3,nm+' MID-DA per GW solar, wind surprise')
ols(D.s2.values,D[['e','we']].values/1e3,'SSP-DA per GW')
# tradable check: yesterday's-known bias: trailing 28d mean error lagged 3 days
D['b28']=D.e.rolling(28,min_periods=14).mean().shift(3);z=D.dropna();print('trailing bias predicts error corr',z.b28.corr(z.e).round(3));ols(z.s.values,z[['b28']].values/1e3,'MID-DA per GW of trailing bias')
D.to_parquet('solar_daily.parquet')
