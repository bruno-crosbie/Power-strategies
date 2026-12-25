"""Derived data for docs/us/. Hourly prices appear only for the four replay weeks; elsewhere block averages."""
import pandas as pd,numpy as np,json,base64,os,sys
R='/tmp/us/';O=sys.argv[1];os.makedirs(O,exist_ok=True)
P=pd.read_pickle(R+'prices.pkl');D=pd.read_parquet(R+'D.parquet');E=pd.read_parquet(R+'eia930.parquet');G=pd.read_parquet(R+'G.parquet');B=pd.read_parquet(R+'battery.parquet');C=pd.read_parquet(R+'C_trades.parquet')
HUB={'ERCOT':'North LMP','PJM':'Western Hub LMP','NYISO':'J - New York City LMP','ISONE':'Internal Hub LMP','MISO':'Indiana Hub LMP','SPP':'South Hub LMP','CAISO':'SP-15 LMP'};M=list(HUB)
b64=lambda a,t:base64.b64encode(np.asarray(a).astype(t).tobytes()).decode()
def i16(x,s):  # nan -> -32768, clipped
    v=np.asarray(x,float)*s;return b64(np.where(np.isfinite(v),np.clip(np.round(v),-32767,32767),-32768),'<i2')
W=lambda n,o:(json.dump(o,open(f'{O}/{n}.json','w'),separators=(',',':')),print(n,os.path.getsize(f'{O}/{n}.json')//1024,'KB'))
# replay weeks
ev=[('Winter storm Elliott, December 2022','2022-12-21','2022-12-26'),('Winter storm Uri, February 2021','2021-02-12','2021-02-18'),('Arctic blast, January 2024','2024-01-13','2024-01-18'),('Mild spring week, April 2024','2024-04-05','2024-04-10')]
evs=[]
for n,a,z in ev:
    T,U,V=[],[],[]
    for d in pd.date_range(a,z):
        q=d-pd.Timedelta(days=1);f=np.load(f'{R}gfs/{q:%Y-%m}.npz');i=q.day-1;T.append(f['t'][i,:8]-273.15);U.append(f['u'][i,:8]);V.append(f['v'][i,:8])   # f24..f45 = 06z D .. 03z D+1
    fill=lambda A:pd.DataFrame(np.concatenate(A).reshape(sum(len(x) for x in A),-1)).interpolate(limit_direction='both').values
    T,U,V=map(fill,(T,U,V));H=pd.date_range(a+' 06:00',periods=len(T)*3,freq='h')  # UTC
    tz={'ERCOT':'America/Chicago','PJM':'America/New_York','NYISO':'America/New_York','ISONE':'America/New_York','MISO':'Etc/GMT+5','SPP':'America/Chicago','CAISO':'America/Los_Angeles'};mk={}
    for m in M:
        L=H.tz_localize('UTC').tz_convert(tz[m]);ix=pd.MultiIndex.from_arrays([L.tz_localize(None).normalize(),L.hour]);p=P[m];da=p['da'][HUB[m]].reindex(ix).values;rt=p['rt'][HUB[m]].reindex(ix).values.copy();rt[rt>9500]=np.nan
        e=E.loc[m].reindex(ix);g=lambda c:[None if not np.isfinite(x) else round(float(x)/1000,2) for x in e[c].where(e[c].abs()<2e5)];r=lambda v:[None if not np.isfinite(x) else round(float(x),1) for x in v]
        mk[m]=dict(da=r(da),rt=r(rt),dem=g('demand'),gas=g('gas'),wind=g('wind'),solar=g('solar'))
    evs.append(dict(name=n,start=a+'T06:00Z',frames=len(T),t=b64(np.clip(np.round((T+45)*3),0,255),'u1'),u=b64(np.clip(np.round(U*4),-127,127),'i1'),v=b64(np.clip(np.round(V*4),-127,127),'i1'),mk=mk))
W('replay',dict(lat0=50,lon0=-126,nlat=27,nlon=61,events=evs))
W('map',json.load(open(R+'map/states.json')))
# forecast-error trades: every block, all variants
d=D[(D.date>='2022-07-01')&(D.date<='2025-06-23')].dropna(subset=['dart','A1','A2','A3']).sort_values(['date','m','b']);d0=pd.Timestamp('2022-07-01')
W('trades',dict(markets=M,start='2022-07-01',n=len(d),day=b64((d.date-d0).dt.days,'<i2'),mi=b64(d.m.map(M.index),'u1'),b=b64(d.b,'u1'),dart=b64(np.round(d.dart*100),'<i4'),A1=i16(d.A1,100),A2=i16(d.A2,100),A3=i16(d.A3,30000),da=b64(np.round(d.da*100),'<i4'),
  load=i16(d.demand/1000,100),fload=i16(d.f_load/1000,100),op=i16(d.dfc/1000,100),wind=i16(d.wind/1000,100),fwind=i16(d.f_wind/1000,100),solar=i16(d.solar/1000,100),fsolar=i16(d.f_solar/1000,100)))
g=G[(G.date>='2022-07-01')].dropna(subset=['pay','B2']).sort_values(['date','path','b']);pa=sorted(G.path.unique());de=G.dropna(subset=['pay']).groupby('path')[['das','rts','pay']].mean()
wb=[]
x=G[(G.path=='ERCOT: West to Houston')].dropna(subset=['f_wind','w_r','rts']);x=x.assign(q=(x.w_r.clip(0,.999)*10).astype(int));wb=[dict(w=int(k)*10+5,da=round(v.das.mean(),2),rt=round(v.rts.mean(),2),n=len(v)) for k,v in x.groupby('q') if len(v)>30]
W('paths',dict(paths=pa,cost=[1 if p[:3] in('ERC','PJM') else 2 for p in pa],start='2022-07-01',day=b64((g.date-d0).dt.days,'<i2'),pi=b64(g.path.map(pa.index),'u1'),b=b64(g.b,'u1'),pay=b64(np.round(g.pay*100),'<i4'),pred=i16(g.B2.clip(-32,32),1000),desc={p:[round(float(z),2) for z in de.loc[p]] for p in pa},windbins=wb))
# supply curve: real-time price by net load decile, 2023-2024
sc={}
for m in M:
    e=E.loc[m];nl=(e.demand-e.wind.fillna(0)-e.solar.fillna(0))/1000;j=pd.DataFrame({'nl':nl,'rt':P[m]['rt'][HUB[m]]}).dropna().loc['2023-01-01':'2024-12-31'];j=j[(j.nl>j.nl.quantile(.001))&(j.nl<j.nl.quantile(.9995))];q=pd.qcut(j.nl.rank(method='first'),40,labels=False)
    q=np.where(j.nl>=j.nl.quantile(.99),40+(j.nl>=j.nl.quantile(.997)),q);k=j.groupby(q).agg(nl=('nl','mean'),rt=('rt','mean'),md=('rt','median'));sc[m]=[[round(float(v),1) for v in r] for r in k.values]
A=json.load(open(R+'resA.json'));BB=json.load(open(R+'resB.json'))
B['y']=B.date.dt.year;B['ym']=B.date.dt.strftime('%Y-%m');bm=B.groupby(['m','ym'])[['rule','best']].mean().round(1)
sh={m:{str(y):[round(float(v),1) for v in P[m]['da'][HUB[m]].loc[f'{y}-04-01':f'{y}-06-23'].groupby(level=1).mean()] for y in range(2021,2026)} for m in M}
cd=C.assign(k=C.p).groupby(['date','m']).k.sum().unstack();spl=json.load(open(R+'split.json'))
SE=json.load(open(R+'second.json'));SE.pop('others')
W('results',dict(second=SE,premium=json.load(open(R+'premium.json')),A=A['A'],stage1=A['stage1'],B={k:BB[k] for k in('val','best','test','corr1','corr12')},supply=sc,split=spl,battery={m:{'ym':list(bm.loc[m].index),'rule':list(bm.loc[m].rule),'best':list(bm.loc[m].best)} for m in M},batt_year={m:{str(y):round(float(v),1) for y,v in B[B.m==m].groupby('y').rule.mean().items()} for m in M},capture=round(float(B.rule.sum()/B.best.sum()),3),shape=sh,
  winter=[dict(d=str(i.date()),p={m:round(float(v)) for m,v in r.items() if np.isfinite(v)},s=round(float(r.sum()))) for i,r in cd.iterrows()]))
