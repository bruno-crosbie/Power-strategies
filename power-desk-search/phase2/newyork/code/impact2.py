"""Own price impact in the day-ahead auction from public bids, solved as finite steps (solver.c). See FINDINGS.md, Costs and price impact."""
import sys,ctypes; sys.path[:0]=['/home/user/desk/phase2/newyork/src']
from common2 import *
P2='/home/user/desk/phase2/newyork/'; HRS=pd.DatetimeIndex((IDX.values[:,None]+np.arange(24)*np.timedelta64(1,'h')).ravel()); POS=pd.Series(np.arange(len(HRS)),index=HRS)
lib=ctypes.CDLL(P2+'src2/solver.so'); A=lambda x,t:np.ascontiguousarray(x,dtype=t).ctypes.data_as(ctypes.c_void_p)
NZM={'PJM':('CENTRL','HUD VL'),'ISNE':('CAPITL','CAPITL'),'ONT':('WEST','WEST'),'HQT':('NORTH','NORTH'),'NLSO':('NORTH','NORTH')}
SCH={'SCH - HQ - NY':'HQT','SCH - HQ_IMPORT_EXPORT':'HQT','SCH - NE - NY':'ISNE','SCH - OH - NY':'ONT','SCH - PJ - NY':'PJM','SCH - HQ_CEDARS':'NLSO'}
CASES={'low':dict(virt=1,cap=1,gen=1,gen_guess=1,imp=1),'middle':dict(virt=1,cap=1,gen=1,gen_guess=1,imp=.5),'high':dict(virt=1,cap=1,gen=1,gen_guess=0,imp=0)}
B0=pd.Timestamp('2022-01-01'); B1=pd.Timestamp('2026-08-31')
_c={}
def load_all():
    if _c: return _c
    sf=pd.read_parquet(P2+'sf.parquet'); nd=[pd.read_parquet(P2+'sf_node.parquet')]
    if os.path.exists(P2+'sf_node_old.parquet'): nd.append(pd.read_parquet(P2+'sf_node_old.parquet'))
    nd=pd.concat(nd); gn=pd.read_csv(P2+'ref/gen_names.csv'); nz=dict(zip(gn['Generator PTID'].astype(str),gn.Zone)); G=[c for c in nd if c not in('year','facility')]
    pl=['Z:'+z for z in Z]+['B:'+b for b in NZM]+['G:'+g for g in G]; pi={p:i for i,p in enumerate(pl)}; Y=range(2006,2027); nf=int(sf.groupby('year').size().max()); S=np.zeros((21,len(pl),nf)); facs={}
    for y in Y:
        q=sf[sf.year==y].reset_index(drop=True); s=q[Z].to_numpy(float).T; n=s.shape[1]; facs[y]={f:i for i,f in enumerate(q.facility)}; k=y-2006; S[k,:11,:n]=s
        for b,(u,v) in NZM.items(): S[k,pi['B:'+b],:n]=(s[Z.index(u)]+s[Z.index(v)])/2
        zz=np.array([Z.index(nz[g]) if nz.get(g) in Z else 2 for g in G]); S[k,16:,:n]=s[zz]
        r=nd[nd.year==y].set_index('facility')[G].reindex(q.facility).to_numpy(float).T
        S[k,16:,:n]=np.where(np.isfinite(r),r,S[k,16:,:n])
    # binding day-ahead constraints
    x=pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(D+'dacon/20*.parquet'))]); x['i']=POS.reindex(x.ts).to_numpy(); x=x.dropna(subset=['i']); x['i']=x.i.astype(int); x['mu']=x.mu.astype(float); x=x.groupby(['i','fac'],as_index=False).mu.sum(); x=x[x.mu.abs()>.01]
    sc=x[x.fac.isin(list(SCH))]; bl=np.zeros((len(HRS),5),bool); bl[sc.i.to_numpy(),[list(NZM).index(SCH[f]) for f in sc.fac]]=1
    x['y']=HRS[x.i.to_numpy()].year; x=x[x.y>=2006]; x['f']=[facs[y].get(f,-1) for y,f in zip(x.y,x.fac)]; x=x[(x.f>=0)&~x.fac.str.startswith('SCH - ')]
    x['r']=np.ptp(S[x.y.to_numpy()-2006,:11][np.arange(len(x)),:,x.f.to_numpy()],axis=1) if len(x)<1 else np.array([np.ptp(S[y-2006,:11,f]) for y,f in zip(x.y.to_numpy(),x.f.to_numpy())])*x.mu.abs()
    x=x[x.r>.02].sort_values(['i','r'],ascending=[True,False]); x=x[x.groupby('i').cumcount()<8]; cp=np.r_[0,np.cumsum(np.bincount(x.i,minlength=len(HRS)))]
    # bid blocks
    L=[]
    for m in pd.date_range(B0,B1,freq='MS'):
        q=pd.read_parquet(P2+f'curves/{m:%Y%m}.parquet'); q['i']+=int(POS[m]); L.append(pd.DataFrame(dict(i=q.i.astype('int32'),p=q.place.map(pi).fillna(-1).astype('int32'),k=q.k.map({k:j for j,k in enumerate(CASES['low'])}).astype('int8'),d=q.d,mw=q.mw)))
    q=pd.concat(L,ignore_index=True); q=q[q.p>=0].sort_values(['i','p'],kind='stable'); b0=POS[B0]; bp=np.r_[0,np.cumsum(np.bincount(q.i-b0,minlength=POS[B1]+24-b0))]
    # hours without bids (whole missing days; last hours of a month, which the UTC-stamped files put in the next month): same hour one week before or after
    ng=np.bincount(q.i[q.k==2]-b0,minlength=len(bp)-1); bad=ng<.3*np.median(ng); rd=np.arange(len(ng)); 
    for t in np.where(bad)[0]:
        for e in(-168,168,-336,336,-24,24):
            if 0<=t+e<len(ng) and not bad[t+e]: rd[t]=t+e; break
    _c['rd']=rd; _c['bad']=bad
    _c.update(S=S,cp=cp,cf=x.f.to_numpy('int32'),mu=x.mu.to_numpy(float),bl=bl,bp=bp,p=q.p.to_numpy(),k=q.k.to_numpy(),d=q.d.to_numpy('float32'),mw=q.mw.to_numpy('float32'),b0=b0); return _c
def donor(ix):
    """day whose bids are used for day ix: itself where bids exist; else the same weekday and season in 2022-24 (before 2022) or a year earlier (after August 2026)."""
    d=IDX[ix]
    if B0<=d<=B1: return ix
    if d>B1: return ix-364
    t=2022+d.year%3; j=ix+364*int(round((t-d.year)*365.25/364)); 
    while IDX[j]<B0: j+=364
    return j
def solve(W,case='middle',s=1.,rf=.02,rm=.015,hours=None,window=None):
    """W: DataFrame days x 264 (net MW). Returns price change (days,24,11) and daily cost in dollars."""
    c=load_all(); ix=IDX.get_indexer(W.index); v=W.to_numpy(float).reshape(len(W),11,24).transpose(0,2,1).reshape(-1,11); hh=(ix[:,None]*24+np.arange(24)).ravel(); dh=(np.array([donor(i) for i in ix])[:,None]*24+np.arange(24)).ravel()-c['b0']
    on=(np.abs(v).sum(1)>0)
    if hours is not None: on&=hours
    sel=np.where(on)[0]; mult=np.array(list(CASES[case].values()),'float32'); dp=np.zeros((len(v),11)); ys=np.zeros((len(v),9)); st=np.zeros(len(v),'int32')
    for a in range(0,len(sel),4000):
        q=sel[a:a+4000]; h=hh[q]; g=c['rd'][dh[q]]; n=c['bp'][g+1]-c['bp'][g]; bp=np.r_[0,np.cumsum(n)]; bi=np.repeat(c['bp'][g]-bp[:-1],n)+np.arange(bp[-1]); rh=np.repeat(np.arange(len(q)),n)
        p=c['p'][bi]; k=c['k'][bi]; m=c['mw'][bi]*mult[k]; im=k==4; m[im]*=~c['bl'][h[rh[im]],p[im]-11]; kn=c['cp'][h+1]-c['cp'][h]; cp=np.r_[0,np.cumsum(kn)]; ci=np.repeat(c['cp'][h]-cp[:-1],kn)+np.arange(cp[-1])
        o=np.zeros((len(q),11)); y=np.zeros((len(q),9)); s_=np.zeros(len(q),'int32'); d=c['d'][bi]; ky=m>0; bp=np.r_[0,np.cumsum(np.bincount(rh[ky],minlength=len(q)))]
        lib.solve(len(q),A(bp,np.int64),A(p[ky],np.int32),A(d[ky],np.float32),A(m[ky],np.float32),A(HRS[h].year.to_numpy()-2006,np.int32),A(c['S'],np.float64),c['S'].shape[1],c['S'].shape[2],A(cp,np.int32),A(c['cf'][ci],np.int32),A(c['mu'][ci],np.float64),A(v[q],np.float64),ctypes.c_double(s),ctypes.c_double(rf),ctypes.c_double(rm),o.ctypes.data_as(ctypes.c_void_p),y.ctypes.data_as(ctypes.c_void_p),s_.ctypes.data_as(ctypes.c_void_p))
        dp[q]=o; ys[q]=y; st[q]=s_
    cost=-(dp*v).sum(1).reshape(len(W),24)
    return dp.reshape(len(W),24,11),pd.Series(cost.sum(1),index=W.index),st,ys
