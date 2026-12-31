"""Inputs for version V1: (a) interface shadow prices, (b) mean past gap on days with a similar set of outages. All known by 05:00 on D-1."""
from common2 import *
FIX='/home/user/desk/phase2/newyork/final_fix'
def state():
    """Daily set of transmission elements out (100 kV and above), as known at the deadline for D: file named D-1 (posted about 09:40 on D-2), elements whose scheduled return is after 12:00 on D."""
    p='/home/user/desk/phase2/newyork/outstate.parquet'
    if os.path.exists(p): return pd.read_parquet(p)
    L=[]
    for f in sorted(glob.glob(D+'outs/20*.parquet')):
        x=pd.read_parquet(f); x=x[x.name.str.contains(r'_?(?:115|120|138|230|345|500|765)(?:KV)?_',regex=True)]
        o=pd.to_datetime(x.out,errors='coerce',format='mixed'); i=pd.to_datetime(x.inn,errors='coerce',format='mixed'); d=pd.to_datetime(x.file,format='%Y%m%d',errors='coerce')
        k=(i>=d+pd.Timedelta('36h'))&(o<=d+pd.Timedelta('24h')); y=pd.DataFrame(dict(d=d[k]+pd.Timedelta('1D'),ptid=x.ptid[k])).drop_duplicates(); L.append(y)
    y=pd.concat(L); y.to_parquet(p); return y
def sim_bias(r,H=60,width=1.0,look=730):
    """r: gap scaled by price level (days x 264). Weight = decay x exp(-distance/width); distance = sum of element weights that differ between the two days.
    Element weight = 1/sqrt(days out) style rarity is not used; an element counts by its voltage class only through membership, equal weights."""
    s=state(); s=s[s.d.isin(IDX)]; n=len(IDX); pos=pd.Series(np.arange(n),index=IDX); 
    out=np.zeros_like(r); s['i']=pos.reindex(s.d).to_numpy(); ids,s['k']=np.unique(s.ptid.to_numpy(),return_inverse=True)
    M=np.zeros((n,len(ids)),'float32'); M[s.i.to_numpy(),s.k.to_numpy()]=1; tot=M.sum(1); have=tot>0; mean=np.zeros(r.shape[1])
    for i in range(1200,n):
        a=max(0,i-1-look); j=slice(a,i-1)   # outcomes to D-2
        dist=tot[i]+tot[j]-2*(M[j]@M[i]); w=np.exp(-dist/ (width*8.0))*0.5**((i-2-np.arange(a,i-1))/H)*have[j]
        if have[i] and w.sum()>1e-9: ne=w.sum()**2/(w**2).sum(); out[i]=(w@r[j])/w.sum()*min(1,ne/(ne+10))
        elif i: out[i]=0
    return out
GR={'ce':r'CENTRAL EAST|ROTTRDAM|N\.SCTLND','seny':r'LEEDS|PLSNTVL|ATHENS|VNWAGNER|CRICKVLY|ROSETON|ROCKTVRN|BUCHAN|LOVETT|SHOEMAKR','nyc':r'GREENWD|VERNON|GOWANUS|FRESHKLS|FARRAGUT|HELLG|HELLTP|ASTORIA|ASTANNEX|JAMAICA|CORONA|RAINEY|MOTTHAVN|W49TH|GOETHALS|GOETHLS|FOXHILLS|KENTAVE|HUDS_AVE',
 'li':r'SHORE_RD|EGRDNC|VALLYSTR|NRTHPORT|PILGRIM|NEWBRDGE|STEWRTAV|BARRETT|ELWOOD|PULASKLI|LAKSUCSS|NPX_1385','west':r'PACKARD|NIAG|SAWYER|HUNTLEY|GARDNVLE|STOLLE|DYSINGER|LOCKPORT','tier':r'MEYER|HILLSIDE|CHEMUNG|E\.TWANDA|OAKDALE|MONTRFL|CODINGTN|WATRCURE','north':r'MOSES|ADIRNDCK|WILLIS|MALONE|BROWNFLS|COLTON|ALCOA|SCRIBA|TAYLORVL|GRASRIVR'}
def shadow():
    """Daily mean shadow price per group, day-ahead and real-time, each facility in the first group that matches."""
    p='/home/user/desk/phase2/newyork/shadow.parquet'
    if os.path.exists(p): return pd.read_parquet(p)
    o={}
    for k,s in(('da','dacon'),('rt','rtcon')):
        x=pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(D+s+'/20*.parquet'))]); x['mu']=x.mu.astype(float).clip(-1000,1000); x['d']=x.ts.dt.normalize(); g=pd.Series(None,index=x.index,dtype=object); x=x.reset_index(drop=True)
        names=pd.Series(x.fac.unique()); lab=pd.Series(None,index=names.values,dtype=object)
        for n,r in GR.items(): m=names.str.contains(r).to_numpy()&lab.isna().to_numpy(); lab[m]=n
        x['g']=x.fac.map(lab); q=x.dropna(subset=['g']).groupby(['d','g']).mu.sum().unstack()/24
        for n in GR: o[k+'_'+n]=q[n].reindex(IDX)
    o=pd.DataFrame(o,index=IDX); o['2005-02-01':]=o['2005-02-01':].fillna(0); o.to_parquet(p); return o
def groups_features(dart,da,lf,X):
    """(a): same form as the frozen b_ inputs: standardised deviation from the recent mean times a zone-hour slope (half-life 300)."""
    S=E.S; n=len(X); lev=pd.Series(da.mean(1)).rolling(7,min_periods=1).mean().clip(lower=8).to_numpy(); r=X/lev[:,None]; Lg=S._lag(lev[:,None],1); Lg[0]=lev[0]
    y=np.nan_to_num(r-S._lag(S._ew(r,150),2)); sh=shadow().reindex(dart.index).fillna(0).reset_index(drop=True)
    def slope(u,H=300,k=.1):
        den=S._ew(u*u,H)
        with np.errstate(all='ignore'):
            den=den+k*np.nan_to_num(np.nansum(den,1)/np.maximum((~np.isnan(den)).sum(1),1))[:,None]; return np.nan_to_num(S._lag(S._ew(y*u,H)/den,2))*u
    F={}
    for c in sh:
        lag=1 if c.startswith('da') else 2          # day-ahead for D-1 posted about 10:00 on D-2; real-time complete to D-2
        s=(sh[c]/lev).shift(lag); d=(s-s.ewm(halflife=20,min_periods=20).mean().shift(1)); sd=d.abs().ewm(halflife=300,min_periods=60).mean().shift(1)+.02
        u=np.nan_to_num(np.clip((d/sd).to_numpy(),-3,3)); F['c_'+c]=slope(np.repeat(u[:,None],S.N,1))*Lg
    return {k:np.nan_to_num(v) for k,v in F.items()}
