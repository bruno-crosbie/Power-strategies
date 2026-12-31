"""Price move caused by extra zonal virtual MW. Net-zero orders w move flows on the binding day-ahead constraints; the market gives back the same flow through every price-sensitive bid.
dp = -H'(H B H')^-1 H w, H = [ones; shift factors of the constraints that bind in the hour], B = MW per $/MWh by zone from public bids. Cost = w'H'(HBH')^-1 H w."""
from common2 import *
HRS=pd.DatetimeIndex((IDX.values[:,None]+np.arange(24)*np.timedelta64(1,'h')).ravel()); POS=pd.Series(np.arange(len(HRS)),index=HRS); YH=np.repeat(IDX.year.to_numpy(),24)
CASES={'low':dict(virt2=1,cap2=1,gen2=1,imp2=1),'middle':dict(virt2=1,cap2=1,gen2=1,imp2=.25),'high':dict(virt2=1,cap2=1)}
def depth(case):
    z=np.load('/home/user/desk/phase2/newyork/depth.npz'); i=POS.reindex(pd.DatetimeIndex(z['ts'])).to_numpy(); B=np.full((len(HRS),11),np.nan); b=sum(z[k]*v for k,v in CASES[case].items()); ok=~np.isnan(i); B[i[ok].astype(int)]=b[ok]
    # hours without bids: before 2022 the 2022-24 mean by season, weekend and hour; after August 2026 the same day type a year earlier
    m=HRS.month.to_numpy()%12//3; h=HRS.hour.to_numpy(); we=(HRS.dayofweek.to_numpy()>=5).astype(int); key=m*48+we*24+h; s=(YH>=2022)&(YH<=2024); 
    M=pd.DataFrame(B[s]).groupby(key[s]).mean().reindex(range(192)).to_numpy(); L=pd.DataFrame(B[(HRS>='2025-09-01')&(HRS<'2026-09-01')]).groupby(key[(HRS>='2025-09-01')&(HRS<'2026-09-01')]).mean().reindex(range(192)).to_numpy()
    n=np.isnan(B[:,0]); e=n&(YH<2022); B[e]=M[key[e]]; e=n&(YH>=2022); B[e]=L[key[e]]; return np.maximum(B,.3)
_c={}
def binding():
    if 'b' in _c: return _c['b']
    x=pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(D+'dacon/20*.parquet'))]); x['i']=POS.reindex(x.ts).to_numpy(); x=x.dropna(subset=['i']); x['i']=x.i.astype(int); x=x[x.mu.astype(float).abs()>.01].drop_duplicates(['i','fac'])
    sf=pd.read_parquet('/home/user/desk/phase2/newyork/sf.parquet'); sf[Z]=sf[Z].sub(sf[Z].mean(axis=1),axis=0); r=sf[Z].abs().max(axis=1); sf=sf[(r>.03)&(r<1.2)]; x['year']=x.ts.dt.year
    x=x.merge(sf.rename(columns={'facility':'fac'}),on=['year','fac']).sort_values('i'); _c['b']=(x.i.to_numpy(),x[Z].to_numpy(float)); return _c['b']
def kernel(case,hours):
    """list of (hour, G) with cost = w'Gw; G is 11x11 and zero where nothing binds across zones."""
    B=depth(case); i,S=binding(); st=np.searchsorted(i,hours); en=np.searchsorted(i,hours,side='right'); G=np.zeros((len(hours),11,11),'float32'); one=np.ones((1,11))
    for n,h in enumerate(hours):
        if en[n]==st[n]: continue
        A=S[st[n]:en[n]]; 
        if len(A)>6: A=A[np.argsort(-np.abs(A).max(1))[:6]]
        H=np.r_[one,A]; Q=(H*B[h])@H.T; Q[np.diag_indices(len(Q))]+=1e-3*np.trace(Q)/len(Q)+np.r_[0,np.full(len(A),.02)]; G[n]=H.T@np.linalg.solve(Q,H)
    return G
def allG(case):
    p=f'/home/user/desk/phase2/newyork/G_{case}.npy'
    if not os.path.exists(p): np.save(p,kernel(case,np.arange(POS[pd.Timestamp('2007-01-01')],len(HRS))))
    return np.load(p,mmap_mode='r')
H0=POS[pd.Timestamp('2007-01-01')]; D0=IDX.get_loc(pd.Timestamp('2007-01-01'))
def cost(W,case,a='2007-01-01',b='2026-12-23'):
    """W: DataFrame days x 264. Daily own-impact cost in dollars."""
    G=allG(case); ix=IDX.get_indexer(W.index); k=ix>=D0; out=np.zeros(len(W)); v=W.to_numpy(float).reshape(len(W),11,24).transpose(0,2,1)
    for n in np.where(k)[0]: g=G[(ix[n]*24-H0):(ix[n]*24-H0+24)]; out[n]=np.einsum('hi,hij,hj->',v[n],g,v[n])
    return pd.Series(out,index=W.index)
if __name__=='__main__':
    PAIR={'West (WEST | CENTRL)':('WEST','CENTRL'),'North (NORTH | MHK VL)':('NORTH','MHK VL'),'Central East (MHK VL | CAPITL)':('MHK VL','CAPITL'),'UPNY-ConEd (HUD VL | MILLWD)':('HUD VL','MILLWD'),'New York City (DUNWOD | N.Y.C.)':('DUNWOD','N.Y.C.'),'Long Island (DUNWOD | LONGIL)':('DUNWOD','LONGIL'),'West to New York City':('WEST','N.Y.C.')}
    R=[]; hh=np.arange(H0,len(HRS)); sel=(YH[hh]>=2022)&(HRS[hh]<'2026-09-01'); mo=HRS[hh].month.to_numpy(); hr=HRS[hh].hour.to_numpy(); sea=np.where(np.isin(mo,(12,1,2)),'Dec-Feb',np.where(np.isin(mo,(3,4,5)),'Mar-May',np.where(np.isin(mo,(6,7,8)),'Jun-Aug','Sep-Nov'))); blk=np.array(['00-06','00-06','00-06','00-06','00-06','00-06','06-10','06-10','06-10','06-10','10-14','10-14','10-14','10-14','14-18','14-18','14-18','14-18','18-22','18-22','18-22','18-22','22-24','22-24'])[hr]
    for c in CASES:
        G=allG(c)
        for n,(a,b) in PAIR.items():
            i,j=Z.index(a),Z.index(b); v=np.array(G[:,i,i]+G[:,j,j]-2*G[:,i,j],float)*50; on=v>1e-4
            def add(split,key,m): R.append(dict(case=c,interface=n,split=split,key=key,share_binding=on[m].mean(),move_when_binding=np.median(v[m&on]) if (m&on).any() else 0,mean_move_binding=v[m&on].mean() if (m&on).any() else 0,p90_when_binding=np.quantile(v[m&on],.9) if (m&on).any() else 0,mean_all_hours=v[m].mean()))
            add('all','2022-26',sel)
            for s in('Dec-Feb','Mar-May','Jun-Aug','Sep-Nov'): add('season',s,sel&(sea==s))
            for s in('00-06','06-10','10-14','14-18','18-22','22-24'): add('hours',s,sel&(blk==s))
            for y in range(2022,2027): add('year',str(y),sel&(YH[hh]==y))
    R=pd.DataFrame(R).round(4); R.to_csv(OUT+'impact_slopes.csv',index=False); q=R[R.split=='all']; print(q.drop(columns=['split','key']).round(2).to_string()); 
    for s in('season','hours','year'): print(R[(R.split==s)&(R.case=='middle')].pivot(index='interface',columns='key',values='mean_all_hours').round(2).to_string())
    W=pd.read_parquet('/home/user/desk/phase2/newyork/w_fix.parquet'); fx=E.data(d='/home/user/desk/phase2/newyork/final_fix')[0]; base=E.pnl(W,fx); T=[]
    for c in CASES:
        k=cost(W,c); k.to_frame('c').to_parquet(f'/home/user/desk/phase2/newyork/impact_base_{c}.parquet')
        for a,b in(('2016','2021'),('2022','2024'),('2025','2026'),('2025','2025'),('2026','2026')): T.append(dict(case=c,period=f'{a}-{b}',impact_per_mwh=round(k[a:b].sum()/base.mwh[a:b].sum(),3),**E.stat(base.assign(cost=base.cost+k),a,b)))
    T=pd.DataFrame(T); print(T.to_string()); T.to_csv(OUT+'impact_full_size.csv',index=False)
