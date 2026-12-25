"""GFS 06z runs, 1 degree, US box 24-50N 126-66W. Day-ahead steps for delivery day D plus the previous day's run for revisions."""
import eccodes as ec,numpy as np,urllib.request,sys,time,pandas as pd,os
from concurrent.futures import ThreadPoolExecutor,ProcessPoolExecutor
B='https://noaa-gfs-bdp-pds.s3.amazonaws.com/'
LAT=np.arange(50,23,-1);LON=np.arange(-126,-65)
R0=[24,27,30,33,36,39,42,45,48,51];R1=[48,54,60,66,72]
F={'t':'TMP:2 m above ground','d':'DPT:2 m above ground','u':'UGRD:80 m above ground','v':'VGRD:80 m above ground','s':'DSWRF:surface'}
def get(u,r=None):
    for k in range(4):
        try:
            q=urllib.request.Request(u,headers={'Range':r} if r else {})
            return urllib.request.urlopen(q,timeout=30).read()
        except urllib.error.HTTPError as e:
            if e.code in(403,404):return None
        except Exception: pass
        time.sleep(.5*2**k)
    return None
def msg(b):
    h=ec.codes_new_from_message(b);v=ec.codes_get_values(h).reshape(181,360);ec.codes_release(h)
    return v[90-LAT][:,LON%360]
def step(a):
    d,h,keys=a
    p=f"{B}gfs.{d:%Y%m%d}/06/{'' if d<pd.Timestamp('2021-03-23') else 'atmos/'}gfs.t06z.pgrb2.1p00.f{h:03d}"
    i=get(p+'.idx'); o={}
    if not i: return a,o
    L=i.decode().splitlines()
    for k in keys:
        n=[j for j,l in enumerate(L) if F[k] in l and (k!='s' or 'ave' in l)]
        if not n: continue
        n=n[0];s=int(L[n].split(':')[1]);e=int(L[n+1].split(':')[1])-1 if n+1<len(L) else ''
        b=get(p,f'bytes={s}-{e}')
        if b: 
            try:o[k]=msg(b).astype('float32')
            except Exception:pass
    return a,o
def month(m):
    f=f'gfs/{m}.npz'
    if os.path.exists(f):return m,'have'
    days=pd.date_range(m+'-01',pd.Timestamp(m+'-01')+pd.offsets.MonthEnd(0));days=days[days<='2026-12-24']
    jobs=[(d,h,'tduvs') for d in days for h in R0]+[(d,h,'tuv') for d in days for h in R1 if h not in(48,)]+[]
    out={k:np.full((len(days),len(R0),len(LAT),len(LON)),np.nan,'float32') for k in F}
    rev={k:np.full((len(days),len(R1),len(LAT),len(LON)),np.nan,'float32') for k in 'tuv'}
    with ThreadPoolExecutor(28) as x:
        for (d,h,_),o in x.map(step,jobs):
            i=(d-days[0]).days
            for k,v in o.items():
                if h in R0: out[k][i,R0.index(h)]=v
                if h in R1 and k in rev: rev[k][i,R1.index(h)]=v
    np.savez_compressed(f,days=days.values,**out,**{'r'+k:v for k,v in rev.items()})
    return m,float(np.isfinite(out['t']).mean())
if __name__=='__main__':
    ms=[str(p) for p in pd.period_range(sys.argv[1],sys.argv[2],freq='M')]
    with ProcessPoolExecutor(4) as x:
        for r in x.map(month,ms): print(r,round(time.time()),flush=True)
