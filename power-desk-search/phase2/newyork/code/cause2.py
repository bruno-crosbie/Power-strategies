from common2 import *
C=comp(); W=wbase().reshape(-1,11,24); yr=IDX.year.to_numpy()
hrs=pd.DatetimeIndex((IDX.values[:,None]+np.arange(24)*np.timedelta64(1,'h')).ravel())
pos=pd.Series(np.arange(len(hrs)),index=hrs)
def lod(k):
    x=pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(D+k+'/20*.parquet'))]); x['mu']=x.mu.astype(float); x=x.groupby(['ts','fac'],as_index=False).mu.sum(); x['i']=pos.reindex(x.ts).to_numpy(); return x.dropna(subset=['i']).astype({'i':int})
da,rt=lod('dacon'),lod('rtcon')
Yd=-np.nan_to_num(C['dacong']).reshape(-1,11,24).transpose(0,2,1).reshape(-1,11).astype(float); Yr=-np.nan_to_num(C['rtcong']).reshape(-1,11,24).transpose(0,2,1).reshape(-1,11).astype(float)
Wh=W.transpose(0,2,1).reshape(-1,11); yh=np.repeat(yr,24)
rows=[]; daily=[]; SFs=[]; gapvar=[]
for y in range(2006,2027):
    m=np.where(yh==y)[0]; lo,hi=m[0],m[-1]+1; n=hi-lo
    a,b=da[(da.i>=lo)&(da.i<hi)],rt[(rt.i>=lo)&(rt.i<hi)]
    tot=pd.concat([a,b]).assign(a=lambda x:x.mu.abs()).groupby('fac').a.sum().sort_values(ascending=False); K=list(tot.index[:140])
    f=lambda q:q[q.fac.isin(K)].pivot_table(index='i',columns='fac',values='mu',aggfunc='sum').reindex(index=range(lo,hi),columns=K).fillna(0).to_numpy()
    A,B=f(a),f(b); wt=1/(1+np.abs(np.r_[Yd[lo:hi],Yr[lo:hi]]).max(1)/50)[:,None]   # limit the pull of scarcity hours
    Q=np.r_[A,B]; Yy=np.r_[Yd[lo:hi],Yr[lo:hi]]; H=(Q*wt).T@Q; lam=1e-3*np.trace(H)/len(K); S=np.linalg.solve(H+lam*np.eye(len(K)),(Q*wt).T@Yy)
    g=Yd[lo:hi]-Yr[lo:hi]; fit=(A-B)@S; w=Wh[lo:hi]; 
    c=((A-B)*(w@S.T)); act=(w*g).sum(); r2=1-((g-fit-(g-fit).mean(1,keepdims=True))**2).sum()/((g-g.mean(1,keepdims=True))**2).sum()
    kk=pd.DataFrame(dict(year=y,facility=K,profit_k=c.sum(0)/1e3,da_mean=A.mean(0),rt_mean=B.mean(0),da_hours=(A!=0).mean(0),rt_hours=(B!=0).mean(0),abs_gap=np.abs(A-B).mean(0)))
    sp=S.max(1)-S.min(1); kk['sf_range']=sp; kk['spread_abs_gap']=sp*kk.abs_gap
    rows.append(kk); daily.append(pd.DataFrame(dict(year=[y],actual_k=[act/1e3],fitted_k=[c.sum()/1e3],r2=[r2])))
    SFs.append(pd.DataFrame(S,columns=Z).assign(year=y,facility=K))
    np.save(f'/home/user/desk/phase2/newyork/sf_{y}.npy',S)
T=pd.concat(rows); F=pd.concat(daily); pd.concat(SFs).to_parquet('/home/user/desk/phase2/newyork/sf.parquet'); T.to_parquet('/home/user/desk/phase2/newyork/con_profit.parquet')
print(F.round(2).to_string())
G=lambda f:('Central East' if f in('CENTRAL EAST - VC','GORDONRD 230 ROTTRDAM 230 1','PORTER   230 ROTTRDAM 230 1') or 'CENTRAL EAST' in f or 'EDIC' in f else f)
T['g']=T.facility.map(G); per=pd.cut(T.year,[2005,2009,2015,2021,2024,2025,2026],labels=['2006-09','2010-15','2016-21','2022-24','2025','2026'])
ny={'2006-09':4,'2010-15':6,'2016-21':6,'2022-24':3,'2025':1,'2026':1}
P=T.groupby(['g',per],observed=False).profit_k.sum().unstack().div(pd.Series(ny)); 
top=P.abs().max(axis=1).sort_values(ascending=False).index[:35]; print(P.loc[top].round(0).to_string())
print('sum',P.sum().round(0).to_dict()); 
