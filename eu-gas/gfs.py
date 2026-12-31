"""2 m temperature at 21 European cities from NOAA GFS 0.5 degree runs, 6-hourly, as issued."""
import concurrent.futures as cf, time, urllib.request
import eccodes as ec, numpy as np, pandas as pd
C={"AT":[(48.21,16.37)],"BE":[(50.85,4.35)],"BG":[(42.70,23.32)],"HR":[(45.81,15.98)],"CZ":[(50.08,14.44)],"DK":[(55.68,12.57)],"FR":[(48.86,2.35),(45.76,4.84)],"DE":[(52.52,13.40),(51.23,6.78)],"HU":[(47.50,19.04)],"IT":[(45.46,9.19),(41.90,12.50)],"LV":[(56.95,24.11)],"NL":[(52.37,4.90)],"PL":[(52.23,21.01)],"PT":[(38.72,-9.14)],"RO":[(44.43,26.10)],"SK":[(48.15,17.11)],"ES":[(40.42,-3.70)],"SE":[(55.60,13.00)]}
P=[(c,i,a,b) for c,v in C.items() for i,(a,b) in enumerate(v)]
def get(u,h={}):
    for k in range(4):
        try: return urllib.request.urlopen(urllib.request.Request(u,headers=h),timeout=30).read()
        except Exception as e:
            if '404' in str(e): return None
            time.sleep(1+k)
def one(a):
    day,f=a; B='https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.%s/00/'%day
    for sub in ('atmos/',''):
        u=B+sub+'gfs.t00z.pgrb2.0p50.f%03d'%f; x=get(u+'.idx')
        if x: break
    if not x: return None
    L=x.decode().splitlines(); i=[k for k,l in enumerate(L) if ':TMP:2 m above ground:' in l]
    if not i: return None
    s=int(L[i[0]].split(':')[1]); e=int(L[i[0]+1].split(':')[1])-1
    g=get(u,{'Range':f'bytes={s}-{e}'}); 
    if g is None: return None
    m=ec.codes_new_from_message(g); v=ec.codes_get_values(m).reshape(361,720)-273.15; ec.codes_release(m)
    r=[]
    for c,_,la,lo in P:
        y=(90-la)*2; xx=(lo%360)*2; y0,x0=int(y),int(xx); fy,fx=y-y0,xx-x0; x1=(x0+1)%720
        r.append(v[y0,x0]*(1-fy)*(1-fx)+v[y0,x1]*(1-fy)*fx+v[y0+1,x0]*fy*(1-fx)+v[y0+1,x1]*fy*fx)
    return [day,f]+[round(float(z),2) for z in r]


# Storage capacity by country, TWh, used as weights. FIT maps the weighted GFS temperature to the Open-Meteo index (October to December 2026).
CAP={"AT": 100.3, "BE": 7.6, "CZ": 45.3, "DE": 247.4, "ES": 35.8, "FR": 123.9, "HU": 68.1, "IT": 203.4, "NL": 144.0, "PL": 36.8, "SK": 37.0, "RO": 33.0, "LV": 24.0}
FIT=(1.03312,-0.77134)


def update(data,last):
    """Add the first day of each missing run up to `last` and the newest full 16-day run."""
    p=data/"gfs_forecasts.csv"; f=pd.read_csv(p,parse_dates=["run","day"]); have=set(f.run[f.run==f.day])
    days=[x for x in pd.date_range(last-pd.Timedelta(days=30),pd.Timestamp.now("UTC").tz_localize(None).normalize()) if x not in have]
    jobs=[(x.strftime("%Y%m%d"),h) for x in days for h in (range(6,265,6) if x==days[-1] else (6,12,18,24))]
    with cf.ThreadPoolExecutor(8) as ex: R=[r for r in ex.map(one,jobs) if r]
    if R:
        cols=[f"{c}{i}" for c,i,_,_ in P]; g=pd.DataFrame(R,columns=["run","f"]+cols); n={c:sum(k[:2]==c[:2] for k in cols) for c in cols}
        w=pd.Series({c:CAP.get(c[:2],0)/n[c] for c in cols}); g["temp"]=FIT[1]+FIT[0]*(g[cols]@(w/w.sum())); g["run"]=pd.to_datetime(g.run)
        g["day"]=g.run+pd.to_timedelta((g.f-1)//24,unit="D"); q=g.groupby(["run","day"]).temp.agg(["mean","size"]).query("size==4")["mean"].round(3).rename("temp").reset_index()
        f=pd.concat([f,q],ignore_index=True).drop_duplicates(["run","day"],keep="last").sort_values(["run","day"]); f.to_csv(p,index=False)
    return f
