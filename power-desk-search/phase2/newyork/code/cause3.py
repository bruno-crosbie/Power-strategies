"""Does the gap come from different limits, different outages or neither? And slow bias against timing."""
from common2 import *
C=comp(); W=wbase().reshape(-1,11,24); yr=IDX.year.to_numpy()
P=np.nan_to_num(C['dap']-C['rtp']).reshape(-1,11,24).astype(float)
hrs=pd.DatetimeIndex((IDX.values[:,None]+np.arange(24)*np.timedelta64(1,'h')).ravel()); pos=pd.Series(np.arange(len(hrs)),index=hrs)
# --- 1 slow against timing: order = trailing mean of own past orders (28 days, to D-1) + remainder; and full-period mean
w=pd.DataFrame(W.reshape(len(IDX),-1),index=IDX); y=P.reshape(len(IDX),-1); net=lambda v:(v*y).sum(1)
rows=[]
yy=pd.DataFrame(y,index=IDX)
for lab,H in(('28-day mean of own orders',28),('91-day mean',91),('365-day mean',365)):
    s=w.shift(1).rolling(H,min_periods=10).mean().fillna(0).to_numpy(); r=w.to_numpy()-s
    for p,a,b in(('2005-15',2005,2015),('2016-21',2016,2021),('2022-24',2022,2024),('2025',2025,2025),('2026',2026,2026)):
        m=(yr>=a)&(yr<=b); g=net(w.to_numpy())[m].sum(); rows.append(dict(split=lab,period=p,slow_share=net(s)[m].sum()/g,timing_share=net(r)[m].sum()/g,slow_mw_share=np.abs(s[m]).sum()/np.abs(w.to_numpy()[m]).sum()))
T=pd.DataFrame(rows).round(3); print(T.to_string()); T.to_csv(OUT+'slow_vs_timing.csv',index=False)
# position life
v=w['2016':].to_numpy(); sgn=np.sign(v); print('share of non-zero orders with the same sign as 1,7,28 days before', [round(float(((sgn[k:]==sgn[:-k])&(sgn[k:]!=0)).sum()/(sgn[k:]!=0).sum()),3) for k in(1,7,28)], 'opposite',[round(float(((sgn[k:]==-sgn[:-k])&(sgn[k:]!=0)).sum()/(sgn[k:]!=0).sum()),3) for k in(1,7,28)])
# --- 2 limits for Central East and others, 2015 on
t=pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(D+'ttc/20*.parquet'))]); t['i']=pos.reindex(t.ts).to_numpy(); t=t.dropna(subset=['i']); t['i']=t.i.astype(int)
f=pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(D+'flow/20*.parquet'))]); f['i']=pos.reindex(f.ts).to_numpy(); f=f.dropna(subset=['i']); f['i']=f.i.astype(int)
def con(k):
    x=pd.concat([pd.read_parquet(q) for q in sorted(glob.glob(D+k+'/20*.parquet'))]); x['mu']=x.mu.astype(float); x['i']=pos.reindex(x.ts).to_numpy(); x=x.dropna(subset=['i']); x['i']=x.i.astype(int); return x
da,rt=con('dacon'),con('rtcon'); n=len(hrs)
g=lambda x,name:np.bincount(x[x.fac==name].i,weights=x[x.fac==name].mu,minlength=n)
yh=np.repeat(yr,24); Wh=W.transpose(0,2,1).reshape(-1,11)
i={z:k for k,z in enumerate(Z)}; west=[i[z] for z in('WEST','GENESE','CENTRL','NORTH','MHK VL')]
Q=-Wh[:,west].sum(1)  # MW of virtual load west (= supply east) of Central East: gains when day-ahead shadow price exceeds real-time
R=[]
for nm,tn,fn in(('CENTRAL EAST - VC','CENT EAST','CENTRAL EAST - VC'),):
    A,B=g(da,nm),g(rt,nm); q=t[t.name==tn].groupby('i')[['dam','ham']].mean().reindex(range(n)); lim=f[f.name==fn].groupby('i').pos.mean().reindex(range(n)).to_numpy()
    d=pd.DataFrame(dict(y=yh,da=A,rt=B,dam=q.dam.to_numpy(),ham=q.ham.to_numpy(),lim=lim,q=Q)).dropna(); d=d[(d.dam>500)&(d.lim>500)&(d.lim<9000)]; d['dl']=d.dam-d.lim; d['g']=d.da-d.rt; d['bind']=(d.da!=0)|(d.rt!=0)
    print(d.groupby('y').agg(da=('da','mean'),rt=('rt','mean'),da_hours=('da',lambda s:(s!=0).mean()),rt_hours=('rt',lambda s:(s!=0).mean()),dam_minus_rt_limit=('dl','mean'),abs_dl=('dl',lambda s:s.abs().mean()),q=('q','mean'),absq=('q',lambda s:s.abs().mean())).round(2).to_string())
    b=d[d.bind]; b=b.assign(bin=pd.cut(b.dl,[-1e4,-200,-50,-5,5,50,200,1e4])); print(b.groupby('bin',observed=True).agg(n=('g','size'),gap=('g','mean'),da=('da','mean'),rt=('rt','mean'),our_q=('q','mean'),profit_k=('g',lambda s:0)).round(2).to_string())
    b=b.assign(pr=b.q*b.g); print('profit k$ on Central East by limit bin, shift factor 1:',(b.groupby('bin',observed=True).pr.sum()/1e3).round().to_dict()); print('corr of limit gap with price gap in binding hours',round(np.corrcoef(b.dl,b.g)[0,1],3)); 
    b.groupby(['y','bin'],observed=True).agg(hours=('g','size'),gap=('g','mean'),mw=('q','mean'),profit_k=('pr',lambda s:s.sum()/1e3)).round(2).reset_index().astype({'bin':str}).to_csv(OUT+'central_east_limits.csv',index=False)
