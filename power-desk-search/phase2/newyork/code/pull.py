"""Second-phase New York downloads. Raw zips are parsed at once and not kept. Usage: pull.py kind first last"""
import os,sys,io,zipfile; 
from concurrent.futures import ThreadPoolExecutor
os.environ['DESK_UNLOCK']='lead'
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common'); import desk
import numpy as np,pandas as pd, gc
B='https://mis.nyiso.com/public/csv/'; O='/home/user/desk/phase2/newyork/data/'
Z=["WEST","GENESE","CENTRL","NORTH","MHK VL","CAPITL","HUD VL","MILLWD","DUNWOD","N.Y.C.","LONGIL"]
def frames(u):
    b=desk.get(B+u)
    if b is None: return []
    z=zipfile.ZipFile(io.BytesIO(b)); out=[]
    for n in sorted(z.namelist()):
        if not n.lower().endswith('.csv'): continue
        x=pd.read_csv(z.open(n),encoding='latin1',skipinitialspace=True); x.columns=[c.strip() for c in x.columns]
        x['file']=os.path.basename(n)[:8]; out.append(x)
    return out
def lbmp(kind,m,suf=''):
    L=frames(f'{kind}/{m:%Y%m}01{kind}_zone_csv{suf}.zip')
    if not L: return None
    x=pd.concat([l.iloc[:,[0,1,3,4,5]].set_axis(['ts','zone','p','loss','cong'],axis=1) for l in L]); x['zone']=x.zone.str.strip(); x=x[x.zone.isin(Z)|(x.zone.isin(['H Q','NPX','O H','PJM']))]
    x['ts']=pd.to_datetime(x.ts); return x.astype({'p':'float32','loss':'float32','cong':'float32'})
def con(kind,m):
    L=frames(f'{kind}/{m:%Y%m}01{kind}_csv.zip')
    if not L: return None
    x=pd.concat(L); x=x.rename(columns={x.columns[0]:'ts','Limiting Facility':'fac','Facility PTID':'ptid','Contingency':'ctg','Constraint Cost($)':'mu'})[['ts','fac','ptid','ctg','mu']]
    x['ts']=pd.to_datetime(x.ts); x['fac']=x.fac.astype(str).str.strip(); x['ctg']=x.ctg.astype(str).str.strip(); x['mu']=pd.to_numeric(x.mu,errors='coerce')
    if kind=='LimitingConstraints':
        t=x.ts.drop_duplicates().sort_values(); 
        x['ts']=x.ts.dt.floor('h'); x=x.groupby(['ts','fac','ptid','ctg'],as_index=False).agg(mu=('mu','sum'),n=('mu','size')); x['mu']/=12.   # 5-minute runs, hourly mean, zero when absent
    return x
def flows(m):
    L=frames(f'ExternalLimitsFlows/{m:%Y%m}01ExternalLimitsFlows_csv.zip')
    if not L: return None
    x=pd.concat(L).iloc[:,[0,1,2,3,4,5]].set_axis(['ts','name','ptid','flow','pos','neg'],axis=1); x['ts']=pd.to_datetime(x.ts).dt.floor('h'); x['name']=x.name.astype(str).str.strip()
    return x.groupby(['ts','name'],as_index=False).agg(flow=('flow','mean'),pos=('pos','mean'),posmin=('pos','min'),neg=('neg','mean')).astype({'flow':'float32','pos':'float32','posmin':'float32','neg':'float32'})
def outs(kind,m):
    a={'outSched':'outSched','schedlineoutages':'SCLineOutages'}[kind]
    L=frames(f'{kind}/{m:%Y%m}01{a}_csv.zip'); out=[]
    for l in L:
        x=l.iloc[:,[0,1,2,3,4]].set_axis(['ts','ptid','name','out','inn'],axis=1); x['file']=l['file']
        if kind!='outSched':
            x['ts']=pd.to_datetime(x.ts); x['h']=x.ts.dt.hour; x=x.groupby(['file','ptid','name'],as_index=False).agg(h0=('h','min'),h1=('h','max'),nh=('h','nunique'),out=('out','last'),inn=('inn','last'))
        out.append(x.astype(str))
    return pd.concat(out) if out else None
def load(kind,m):
    L=frames(f'{kind}/{m:%Y%m}01{kind}_csv.zip')
    if not L: return None
    x=pd.concat(L); x=x.rename(columns={x.columns[0]:'ts'}); x['ts']=pd.to_datetime(x.ts); x['Name']=x.Name.str.strip(); return x.drop(columns=[c for c in ('Time Zone','PTID','file') if c in x])
def ttc(m):
    L=frames(f'atc_ttc/{m:%Y%m}01atc_ttc_csv.zip')
    if not L: return None
    x=pd.concat(L); y=x.iloc[:,[0,1,2]].set_axis(['name','ts','dam'],axis=1); h=[c for c in x.columns if c.startswith('TTC') and 'DAM' not in c]
    y['ham']=x[h].apply(pd.to_numeric,errors='coerce').mean(axis=1); y['dam']=pd.to_numeric(y.dam,errors='coerce'); y['ts']=pd.to_datetime(y.ts,errors='coerce'); return y
F={'da':lambda m:lbmp('damlbmp',m),'rt':lambda m:lbmp('rtlbmp',m),'rtprev':lambda m:lbmp('rtlbmp',m,'_prev'),'dacon':lambda m:con('DAMLimitingConstraints',m),'rtcon':lambda m:con('LimitingConstraints',m),
 'flow':flows,'outs':lambda m:outs('outSched',m),'rtouts':lambda m:outs('schedlineoutages',m),'zbl':lambda m:load('zonalBidLoad',m),'pal':lambda m:load('palIntegrated',m),'ttc':ttc}
def one(a):
    k,m=a; p=f'{O}{k}/{m:%Y%m}.parquet'
    if os.path.exists(p): return
    try:
        x=F[k](m)
        if x is not None: x.to_parquet(p+'.p',index=False); os.replace(p+'.p',p)
        else: print('none',k,m.date(),flush=True)
    except Exception as e: print('ERR',k,m.date(),repr(e)[:200],flush=True)
    gc.collect()
if __name__=='__main__':
    k,a,b=sys.argv[1:4]; os.makedirs(O+k,exist_ok=True); n=int(sys.argv[4]) if len(sys.argv)>4 else 3
    with ThreadPoolExecutor(n) as ex: list(ex.map(one,[(k,m) for m in pd.date_range(a,b,freq='MS')][::-1]))
    print('done',k,flush=True)
