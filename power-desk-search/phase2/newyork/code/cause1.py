from common2 import *
C=comp(); W=wbase().reshape(-1,11,24); yr=IDX.year.to_numpy(); ok=yr>=2004
f=lambda k:np.nan_to_num(C[k]).reshape(-1,11,24).astype(float)
P,L,G=f('dap')-f('rtp'),f('daloss')-f('rtloss'),-(f('dacong')-f('rtcong'))
nan=np.isnan(C['dap']-C['rtp']).reshape(-1,11,24); P[nan]=L[nan]=G[nan]=0
En=P-L-G; print('energy part spread across zones (should be ~0):',np.abs(En-En.mean(1,keepdims=True)).max(1).mean(), 'net MW',np.abs(W.sum(1)).mean())
per=np.where(yr<=2009,'2004-09',np.where(yr<=2015,'2010-15',np.where(yr<=2021,'2016-21',np.where(yr<=2024,'2022-24',yr.astype(str)))))
fee=fees(W); mw=np.abs(W)
rows=[]
def add(split,key,mask3):
    for p in ['2004-09','2010-15','2016-21','2022-24','2025','2026']:
        m=(per==p)&ok; M=mask3 if mask3.ndim==3 else np.broadcast_to(mask3[:,None,None],W.shape)
        s=lambda A:(A*M)[m].sum()
        n=m.sum()/365.25
        rows.append(dict(split=split,key=key,period=p,gross_k_yr=s(W*P)/n/1e3,congestion_k_yr=s(W*G)/n/1e3,loss_k_yr=s(W*L)/n/1e3,energy_k_yr=s(W*En)/n/1e3,fees_k_yr=s(fee)/n/1e3,mwh_day=s(mw)/m.sum(),net_per_mwh=(s(W*P)-s(fee))/max(s(mw),1)))
one=np.ones_like(W); add('all','all',one)
for i,z in enumerate(Z): M=np.zeros_like(W);M[:,i]=1; add('zone',z,M)
for a,b in((0,6),(6,10),(10,14),(14,18),(18,22),(22,24)): M=np.zeros_like(W);M[:,:,a:b]=1; add('hours',f'{a:02d}-{b:02d}',M)
mo=IDX.month.to_numpy()
for n,s in(('Dec-Feb',(12,1,2)),('Mar-May',(3,4,5)),('Jun-Aug',(6,7,8)),('Sep-Nov',(9,10,11))): add('season',n,np.isin(mo,s).astype(float))
we=IDX.dayofweek.to_numpy()>=5; add('day','weekend',we.astype(float)); add('day','weekday',(~we).astype(float))
# load level: day-average forecast load, rank within calendar year
_,_,lf=E.data(); ld=lf['nyiso'].mean(axis=1).reindex(IDX); r=ld.groupby(ld.index.year).rank(pct=True).to_numpy()
for n,a,b in(('lowest quarter',0,.25),('second',.25,.5),('third',.5,.75),('highest quarter',.75,1.01)): add('load',n,((r>=a)&(r<b)).astype(float))
add('side','supply',(W>0).astype(float)); add('side','load',(W<0).astype(float))
T=pd.DataFrame(rows).round(2); T.to_csv(OUT+'cause_splits.csv',index=False)
pd.set_option('display.width',250,'display.max_rows',500)
for s in T.split.unique():
    q=T[T.split==s]; print('\n',s); print(q.pivot(index='key',columns='period',values='gross_k_yr').loc[q.key.unique()].round(0).to_string()); 
    if s in('all',): print(q.to_string())
    if s in('zone','hours','season'): print(q.pivot(index='key',columns='period',values='congestion_k_yr').loc[q.key.unique()].round(0).to_string()); print(q.pivot(index='key',columns='period',values='net_per_mwh').loc[q.key.unique()].round(2).to_string())
# tree of interfaces: net position on the far side times the change of gap across the edge
i={z:k for k,z in enumerate(Z)}
ED={'West (WEST | GENESE)':(['WEST'],'GENESE','WEST'),'GENESE | CENTRL':(['WEST','GENESE'],'CENTRL','GENESE'),'CENTRL | MHK VL':(['WEST','GENESE','CENTRL'],'MHK VL','CENTRL'),'Moses South (NORTH | MHK VL)':(['NORTH'],'MHK VL','NORTH'),
 'Central East (MHK VL | CAPITL)':(['WEST','GENESE','CENTRL','NORTH','MHK VL'],'CAPITL','MHK VL'),'CAPITL | HUD VL':(['WEST','GENESE','CENTRL','NORTH','MHK VL','CAPITL'],'HUD VL','CAPITL'),
 'UPNY-ConEd (HUD VL | MILLWD)':(['WEST','GENESE','CENTRL','NORTH','MHK VL','CAPITL','HUD VL'],'MILLWD','HUD VL'),'MILLWD | DUNWOD':(['WEST','GENESE','CENTRL','NORTH','MHK VL','CAPITL','HUD VL','MILLWD'],'DUNWOD','MILLWD'),
 'Dunwoodie South (DUNWOD | N.Y.C.)':(['N.Y.C.'],'DUNWOD','N.Y.C.'),'Long Island (DUNWOD | LONGIL)':(['LONGIL'],'DUNWOD','LONGIL')}
R=[]
tot=(W*P)[ok].sum(); acc=0
for n,(side,a,b) in ED.items():
    Q=W[:,[i[z] for z in side]].sum(1)
    for p in ['2004-09','2010-15','2016-21','2022-24','2025','2026']:
        m=(per==p)&ok; ny=m.sum()/365.25
        g=(Q*(G[:,i[b]]-G[:,i[a]]))[m].sum(); l=(Q*(L[:,i[b]]-L[:,i[a]]))[m].sum(); acc+=(g+l) if True else 0
        sp=(G[:,i[b]]-G[:,i[a]])[m]
        R.append(dict(interface=n,period=p,congestion_k_yr=g/ny/1e3,loss_k_yr=l/ny/1e3,mean_abs_net_mw=np.abs(Q[m]).mean(),da_basis=(-(f('dacong')[:,i[a]]-f('dacong')[:,i[b]]))[m].mean(),mean_gap=sp.mean(),mean_abs_gap=np.abs(sp).mean()))
R=pd.DataFrame(R).round(3); R.to_csv(OUT+'cause_interface.csv',index=False); print('tree total/actual',acc/tot)
for c in('congestion_k_yr','loss_k_yr','mean_abs_gap','mean_abs_net_mw','mean_gap'): print('\n',c); print(R.pivot(index='interface',columns='period',values=c).loc[list(ED)].round(2).to_string())
